//! `brokkr-ctl blender`: a caller of the Blender add-on's store. It writes one intent
//! document per `send` and reads receipts and the host snapshot. The add-on decides.

use anyhow::{Context, Result, anyhow, bail};
use cultcache_rs::{CacheBackingStore, CultCacheEnvelope, SingleFileMessagePackBackingStore};
use serde_json::{Map, Value};
use std::path::PathBuf;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const INTENT_SCHEMA: &str = "brokkr.blender.command_intent.v0";
pub const RECEIPT_SCHEMA: &str = "brokkr.blender.command_receipt.v0";
pub const SNAPSHOT_SCHEMA: &str = "brokkr.blender.host_snapshot.v0";
const INTENT_PREFIX: &str = "blender/commands/";
const RECEIPT_PREFIX: &str = "blender/receipts/";
const SNAPSHOT_KEY: &str = "blender/host/current";
const RESERVED: [&str; 5] = ["schema", "commandId", "action", "requestedBy", "note"];
const DEFAULT_TIMEOUT_SECS: u64 = 60;
const POLL: Duration = Duration::from_millis(200);
const MAX_TIMEOUT: Duration = Duration::from_secs(24 * 3600);

/// What a receipt (or its absence) says; the exit code derives from it and from nothing else.
pub enum Outcome {
    Accepted,
    Failed,
    Stopped,
    Timeout,
}

impl Outcome {
    pub fn code(&self) -> i32 {
        match self {
            Outcome::Accepted => 0,
            Outcome::Failed => 2,
            Outcome::Stopped => 3,
            Outcome::Timeout => 4,
        }
    }

    pub fn from_status(status: &str) -> Outcome {
        match status {
            "accepted" => Outcome::Accepted,
            "stopped" => Outcome::Stopped,
            _ => Outcome::Failed, // denied, failed, and any status this tool does not know
        }
    }
}

#[derive(Default)]
struct Options {
    store: Option<PathBuf>,
    agent: Option<String>,
    note: String,
    sets: Vec<String>,
    no_wait: bool,
    timeout: Option<Duration>,
    help: bool,
    last: Option<usize>,
    positional: Vec<String>,
}

fn parse(args: &[String]) -> Result<Options> {
    let mut options = Options::default();
    let mut iter = args.iter();
    while let Some(arg) = iter.next() {
        let mut value = |name: &str| {
            iter.next()
                .cloned()
                .ok_or_else(|| anyhow!("{name} needs a value"))
        };
        match arg.as_str() {
            "--store" => options.store = Some(PathBuf::from(value("--store")?)),
            "--agent" => options.agent = Some(value("--agent")?),
            "--note" => options.note = value("--note")?,
            "--set" => options.sets.push(value("--set")?),
            "--no-wait" => options.no_wait = true,
            "--help" | "-h" => options.help = true,
            "--timeout" => {
                let raw = value("--timeout")?;
                let secs: f64 = raw
                    .parse()
                    .map_err(|_| anyhow!("--timeout wants seconds, got {raw:?}"))?;
                options.timeout = Some(
                    Duration::try_from_secs_f64(secs)
                        .ok()
                        .filter(|limit| *limit <= MAX_TIMEOUT)
                        .ok_or_else(|| {
                            anyhow!("--timeout wants seconds between 0 and {}", MAX_TIMEOUT.as_secs())
                        })?,
                );
            }
            "--last" => {
                let raw = value("--last")?;
                options.last = Some(
                    raw.parse()
                        .map_err(|_| anyhow!("--last wants a count, got {raw:?}"))?,
                );
            }
            flag if flag.starts_with("--") => bail!("unknown option {flag}"),
            _ => options.positional.push(arg.clone()),
        }
    }
    Ok(options)
}

/// Runs one `blender` subcommand and returns the process exit code.
pub fn run(args: &[String]) -> Result<i32> {
    let Some((sub, rest)) = args.split_first() else {
        print!("{}", group_help());
        return Ok(1);
    };
    if matches!(sub.as_str(), "--help" | "-h" | "help") {
        print!("{}", group_help());
        return Ok(0);
    }
    let options = parse(rest)?;
    if options.help {
        print!("{}", if sub == "send" { send_help() } else { group_help() });
        return Ok(0);
    }
    match sub.as_str() {
        "send" => send(&options, one_positional(&options, "send <action> [--set key=json]...")?),
        "look" => {
            if !options.positional.is_empty() || !options.sets.is_empty() {
                bail!("usage: brokkr-ctl blender look [--note text] [--agent name] [--no-wait] [--timeout secs]");
            }
            send(&options, "look")
        }
        "wait" => {
            let id = one_positional(&options, "wait <commandId>")?;
            let store = open_store(&options)?;
            wait_for_receipt(&store, id, timeout(&options))
        }
        "receipts" => receipts(&open_store(&options)?, options.last),
        "status" => status(&open_store(&options)?),
        other => bail!("unknown subcommand {other:?}; try `brokkr-ctl blender --help`"),
    }
}

fn one_positional<'a>(options: &'a Options, usage: &str) -> Result<&'a str> {
    match options.positional.as_slice() {
        [one] => Ok(one),
        _ => bail!("usage: brokkr-ctl blender {usage}"),
    }
}

fn timeout(options: &Options) -> Duration {
    options.timeout.unwrap_or(Duration::from_secs(DEFAULT_TIMEOUT_SECS))
}

/// The add-on creates its store; naming a path that is not there is a typo, not a request
/// to make a second store.
fn open_store(options: &Options) -> Result<SingleFileMessagePackBackingStore> {
    let path = options
        .store
        .clone()
        .or_else(|| std::env::var_os("BROKKR_BLENDER_STORE").map(PathBuf::from))
        .ok_or_else(|| anyhow!("no store: pass --store <path> or set BROKKR_BLENDER_STORE"))?;
    // The add-on resolves its store against the blend file; ctl cannot know that, so it takes none.
    if !path.is_absolute() {
        bail!("store {} must be an absolute path", path.display());
    }
    // A staged replace swaps the path itself, which would turn a link into a diverged copy.
    let meta = std::fs::symlink_metadata(&path)
        .map_err(|_| anyhow!("store {} does not exist; the add-on creates it", path.display()))?;
    if meta.file_type().is_symlink() || !meta.is_file() {
        bail!("store {} must be the add-on's regular file, not a link", path.display());
    }
    // The same swap would leave a second name on the old bytes.
    if link_count(&path)? > 1 {
        bail!("store {} has more than one hard link; it must be the add-on's only name for the file", path.display());
    }
    Ok(SingleFileMessagePackBackingStore::new(path))
}

#[cfg(unix)]
fn link_count(path: &std::path::Path) -> Result<u64> {
    use std::os::unix::fs::MetadataExt;
    Ok(std::fs::metadata(path)?.nlink())
}

/// std's `number_of_links` is unstable, so ask the handle.
#[cfg(windows)]
fn link_count(path: &std::path::Path) -> Result<u64> {
    use std::os::windows::io::AsRawHandle;
    use windows_sys::Win32::Storage::FileSystem::{BY_HANDLE_FILE_INFORMATION, GetFileInformationByHandle};
    let file = std::fs::File::open(path)?;
    let mut info = std::mem::MaybeUninit::<BY_HANDLE_FILE_INFORMATION>::zeroed();
    // SAFETY: the handle is live for the call and `info` is a writable BY_HANDLE_FILE_INFORMATION.
    let ok = unsafe { GetFileInformationByHandle(file.as_raw_handle() as _, info.as_mut_ptr()) };
    if ok == 0 {
        return Err(std::io::Error::last_os_error().into());
    }
    // SAFETY: the call succeeded, so it filled the struct.
    Ok(u64::from(unsafe { info.assume_init() }.nNumberOfLinks))
}

fn requested_by(options: &Options) -> Result<String> {
    let instance = std::env::var("EUREKA_INSTANCE").unwrap_or_default();
    let agent = options
        .agent
        .clone()
        .or_else(|| std::env::var("BROKKR_AGENT").ok())
        .unwrap_or_default();
    if instance.trim().is_empty() || agent.trim().is_empty() {
        bail!("an intent must be attributed: set EUREKA_INSTANCE and pass --agent or set BROKKR_AGENT");
    }
    Ok(format!("{}/{}", instance.trim(), agent.trim()))
}

fn build_intent(
    action: &str,
    command_id: &str,
    requested_by: &str,
    note: &str,
    sets: &[String],
) -> Result<Value> {
    if action.is_empty() || !action.chars().all(|c| c.is_ascii_alphanumeric()) {
        bail!("action must be letters and digits, e.g. createObject");
    }
    let mut map = Map::new();
    for set in sets {
        let (key, raw) = set
            .split_once('=')
            .ok_or_else(|| anyhow!("--set wants key=json, got {set:?}"))?;
        if key.is_empty() || RESERVED.contains(&key) {
            bail!("--set cannot name {key:?}: it is written by brokkr-ctl");
        }
        let value: Value = serde_json::from_str(raw)
            .with_context(|| format!("--set {key}: {raw:?} is not JSON (strings need quotes)"))?;
        map.insert(key.to_string(), value);
    }
    map.insert("schema".into(), INTENT_SCHEMA.into());
    map.insert("commandId".into(), command_id.into());
    map.insert("action".into(), action.into());
    map.insert("requestedBy".into(), requested_by.into());
    map.insert("note".into(), note.into());
    Ok(Value::Object(map))
}

fn send(options: &Options, action: &str) -> Result<i32> {
    let requested_by = requested_by(options)?;
    let mut store = open_store(options)?;
    let command_id = uuid::Uuid::now_v7().simple().to_string();
    let intent = build_intent(action, &command_id, &requested_by, &options.note, &options.sets)?;
    store.push(&CultCacheEnvelope {
        key: format!("{INTENT_PREFIX}{command_id}"),
        r#type: INTENT_SCHEMA.to_string(),
        payload: rmp_serde::to_vec(&intent)?,
        stored_at: iso_now(),
        schema_id: Some(INTENT_SCHEMA.to_string()),
    })?;
    println!("commandId: {command_id}");
    if options.no_wait {
        return Ok(0);
    }
    wait_for_receipt(&store, &command_id, timeout(options))
}

fn read_receipt(store: &SingleFileMessagePackBackingStore, id: &str) -> Result<Option<Value>> {
    let key = format!("{RECEIPT_PREFIX}{id}");
    for envelope in store.pull_all()? {
        if envelope.key == key && envelope.r#type == RECEIPT_SCHEMA {
            return Ok(Some(decode(&envelope)?));
        }
    }
    Ok(None)
}

fn wait_for_receipt(
    store: &SingleFileMessagePackBackingStore,
    id: &str,
    limit: Duration,
) -> Result<i32> {
    match poll_until(limit, POLL, || read_receipt(store, id))? {
        Some(receipt) => {
            print_fields(&receipt);
            let status = receipt.get("status").and_then(Value::as_str).unwrap_or("");
            Ok(Outcome::from_status(status).code())
        }
        None => {
            println!("status: timeout");
            Ok(Outcome::Timeout.code())
        }
    }
}

/// Reads until `read` yields a value or `limit` passes, sleeping `poll` between reads.
fn poll_until<T>(
    limit: Duration,
    poll: Duration,
    mut read: impl FnMut() -> Result<Option<T>>,
) -> Result<Option<T>> {
    let started = Instant::now();
    loop {
        if let Some(found) = read()? {
            return Ok(Some(found));
        }
        if started.elapsed() >= limit {
            return Ok(None);
        }
        thread::sleep(poll);
    }
}

fn receipts(store: &SingleFileMessagePackBackingStore, last: Option<usize>) -> Result<i32> {
    let mut found = Vec::new();
    for envelope in store.pull_all()? {
        if envelope.key.starts_with(RECEIPT_PREFIX) && envelope.r#type == RECEIPT_SCHEMA {
            found.push(decode(&envelope)?);
        }
    }
    found.sort_by_key(|receipt| {
        receipt
            .get("observedAt")
            .and_then(Value::as_str)
            .unwrap_or("")
            .to_string()
    });
    let skip = last.map_or(0, |n| found.len().saturating_sub(n));
    for (index, receipt) in found.iter().skip(skip).enumerate() {
        if index > 0 {
            println!();
        }
        print_fields(receipt);
    }
    Ok(0)
}

fn status(store: &SingleFileMessagePackBackingStore) -> Result<i32> {
    for envelope in store.pull_all()? {
        if envelope.key == SNAPSHOT_KEY && envelope.r#type == SNAPSHOT_SCHEMA {
            let snapshot = decode(&envelope)?;
            for key in [
                "observedAt",
                "blenderVersion",
                "projectPath",
                "mode",
                "activeScene",
                "activeObjectName",
                "selectedObjectNames",
                "objectCount",
                "agentCommandsEnabled",
            ] {
                if let Some(value) = snapshot.get(key) {
                    print_field(key, value);
                }
            }
            return Ok(0);
        }
    }
    bail!("the store holds no host snapshot yet; is the add-on's server running?")
}

fn decode(envelope: &CultCacheEnvelope) -> Result<Value> {
    cultcache_rs::decode_payload::<Value>(&envelope.payload)
        .with_context(|| format!("{} is not one MessagePack value", envelope.key))
}

fn print_fields(value: &Value) {
    match value.as_object() {
        Some(map) => map.iter().for_each(|(key, value)| print_field(key, value)),
        None => println!("value: {value}"),
    }
}

fn print_field(key: &str, value: &Value) {
    match value {
        Value::String(text) => println!("{key}: {text}"),
        other => println!("{key}: {other}"),
    }
}

/// UTC, microseconds, `+00:00`: the form the Python node stamps.
fn iso_now() -> String {
    let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default();
    iso_from(now.as_secs() as i64, now.subsec_micros())
}

fn iso_from(secs: i64, micros: u32) -> String {
    let days = secs.div_euclid(86_400);
    let rem = secs.rem_euclid(86_400);
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}.{micros:06}+00:00",
        rem / 3_600,
        rem % 3_600 / 60,
        rem % 60
    )
}

pub fn group_help() -> String {
    "\
brokkr-ctl blender: send typed intents to the live Blender add-on and read what it did.

  send <action> [--set key=json]... [--note text] [--agent name] [--no-wait] [--timeout secs]
      Write one intent, then wait for its receipt and print it. `send --help` lists actions.
  look [--note text] [--agent name] [--no-wait] [--timeout secs]
      `send look`: capture the 3D view she is looking at. The receipt prints lookPath (a PNG), her
      Edit Mode selection, and how many edits she made since this agent last looked.
  wait <commandId> [--timeout secs]   Wait for a receipt and print it.
  receipts [--last n]                 Print stored receipts, oldest first.
  status                              Print the host snapshot summary, agentCommandsEnabled included.

Every command needs --store <path> or $BROKKR_BLENDER_STORE (the add-on's .ccmp).
send needs $EUREKA_INSTANCE and --agent or $BROKKR_AGENT; requestedBy is '<instance>/<agent>'.
Output is 'key: value' lines. Exit: 0 accepted, 2 denied or failed, 3 stopped, 4 timeout,
1 usage or store error. brokkr-ctl validates nothing about an action: the add-on does, and
its refusal comes back in the receipt.
"
    .to_string()
}

pub fn send_help() -> String {
    let mut text = String::from(
        "\
brokkr-ctl blender send <action> [--set key=json]... [--note text] [--agent name] [--no-wait] [--timeout secs]

--set takes JSON: --set objectType='\"MESH\"' --set location='[0,0,1]'. brokkr-ctl writes schema,
commandId, action, requestedBy and note itself; --set cannot name them. Fields below are what the
add-on reads; it validates them and refuses in the receipt. Targets also accept objectName.

actions:
",
    );
    for (action, fields) in ACTIONS {
        text.push_str(&format!("  {action}\n"));
        for (name, kind, note) in *fields {
            text.push_str(&format!("      {name}: {kind}  {note}\n"));
        }
    }
    text
}

type Field = (&'static str, &'static str, &'static str);

/// Help text only: what the add-on's `execute_command` dispatches and reads at the base commit.
const ACTIONS: &[(&str, &[Field])] = &[
    (
        "createObject",
        &[
            ("objectType", "string", "MESH | LIGHT | CAMERA | EMPTY (default EMPTY)"),
            ("name", "string", ""),
            ("location", "[x,y,z]", ""),
            ("size", "number", "MESH"),
            ("meshType", "string", "CUBE"),
            ("lightType", "string", "LIGHT"),
            ("emptyDisplayType", "string", "EMPTY"),
        ],
    ),
    ("deleteObject", &[("targetObjectName", "string", "")]),
    (
        "setObjectTransform",
        &[
            ("targetObjectName", "string", ""),
            ("location", "[x,y,z]", ""),
            ("rotationEuler", "[x,y,z]", "radians"),
            ("scale", "[x,y,z]", ""),
        ],
    ),
    (
        "setObjectVisibility",
        &[("targetObjectName", "string", ""), ("visible", "bool", "")],
    ),
    (
        "setObjectParent",
        &[
            ("targetObjectName", "string", ""),
            ("parentObjectName", "string", "empty clears the parent"),
        ],
    ),
    (
        "setObjectCustomProperty",
        &[
            ("targetObjectName", "string", ""),
            ("propertyName", "string", ""),
            ("value", "json", ""),
        ],
    ),
    (
        "selectObject",
        &[("targetObjectName", "string", ""), ("clearSelection", "bool", "default true")],
    ),
    (
        "assignMaterial",
        &[
            ("targetObjectName", "string", ""),
            ("materialName", "string", ""),
            ("color", "[r,g,b] or [r,g,b,a]", "linear, 0..1"),
        ],
    ),
    (
        "importGltf",
        &[("filepath", "string", "inside the add-on's import directory")],
    ),
    (
        "exportGltf",
        &[
            ("filepath", "string", ".glb or .gltf inside the add-on's output directory"),
            ("extras", "bool", ""),
            ("yUp", "bool", ""),
            ("applyModifiers", "bool", ""),
            ("selection", "[string]", "object names"),
        ],
    ),
    (
        "setCamera",
        &[
            ("targetObjectName", "string", ""),
            ("lens", "number", "mm"),
            ("cameraType", "string", ""),
            ("orthoScale", "number", ""),
            ("clipStart", "number", ""),
            ("clipEnd", "number", ""),
            ("panoramaType", "string", ""),
            ("active", "bool", "make it the scene camera"),
        ],
    ),
    (
        "setLight",
        &[
            ("targetObjectName", "string", ""),
            ("energy", "number", ""),
            ("color", "[r,g,b]", "linear, 0..1"),
            ("lightType", "string", ""),
        ],
    ),
    (
        "setWorld",
        &[
            ("worldName", "string", ""),
            ("color", "[r,g,b]", "linear, 0..1"),
            ("strength", "number", ""),
        ],
    ),
    (
        "renderStill",
        &[
            ("outputPath", "string", "inside the add-on's output directory"),
            ("engine", "string", ""),
            ("resolutionX", "integer", ""),
            ("resolutionY", "integer", ""),
            ("cameraName", "string", ""),
        ],
    ),
    ("look", &[]),
    (
        "createNodeGroup",
        &[
            ("treeKey", "string", ""),
            ("interface", "[{inOut,name,type,default?}]", "types: Geometry Float Int Bool Vector"),
        ],
    ),
    (
        "addNode",
        &[
            ("treeKey", "string", ""),
            ("id", "string", "brokkr's key for the node"),
            ("blIdname", "string", "GeometryNode*, FunctionNode* or ShaderNode*"),
            ("location", "[x,y]", ""),
            ("label", "string", ""),
            ("properties", "object", "enum, bool, int or float node settings"),
            ("inputs", "object", "unlinked input defaults"),
        ],
    ),
    ("removeNode", &[("treeKey", "string", ""), ("id", "string", "")]),
    (
        "linkSockets",
        &[
            ("treeKey", "string", ""),
            ("fromNode", "string", ""),
            ("fromSocket", "string", ""),
            ("toNode", "string", ""),
            ("toSocket", "string", ""),
        ],
    ),
    (
        "unlinkSockets",
        &[
            ("treeKey", "string", ""),
            ("toNode", "string", ""),
            ("toSocket", "string", ""),
            ("fromNode", "string", "optional"),
            ("fromSocket", "string", "optional"),
        ],
    ),
    (
        "addModifier",
        &[
            ("objectName", "string", ""),
            ("treeKey", "string", ""),
            ("modifierName", "string", "default Brokkr GeoNodes"),
        ],
    ),
    (
        "removeModifier",
        &[("objectName", "string", ""), ("modifierName", "string", "")],
    ),
    (
        "setModifierInput",
        &[
            ("objectName", "string", ""),
            ("modifierName", "string", ""),
            ("socket", "string", "identifier or unique interface name"),
            ("value", "json", "Float, Int, Bool or Vector"),
        ],
    ),
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn iso_matches_the_python_form() {
        assert_eq!(iso_from(0, 0), "1970-01-01T00:00:00.000000+00:00");
        assert_eq!(iso_from(1_795_800_558, 813_099), "2026-11-27T17:29:18.813099+00:00");
    }

    #[test]
    fn intent_carries_reserved_fields_and_refuses_overrides() {
        let sets = vec!["objectType=\"MESH\"".to_string(), "location=[0,0,1]".to_string()];
        let intent = build_intent("createObject", "abc", "nibu/hands", "n", &sets).unwrap();
        assert_eq!(intent["requestedBy"], "nibu/hands");
        assert_eq!(intent["objectType"], "MESH");
        assert_eq!(intent["location"][2], 1);
        for bad in ["requestedBy=\"x\"", "commandId=\"x\"", "action=\"x\"", "novalue", "k=notjson"] {
            assert!(
                build_intent("createObject", "abc", "a/b", "", &[bad.to_string()]).is_err(),
                "{bad}"
            );
        }
        assert!(build_intent("../x", "abc", "a/b", "", &[]).is_err());
    }

    #[test]
    fn polling_sleeps_between_reads_and_stops_at_the_limit() {
        let mut reads = 0;
        let found: Option<u8> = poll_until(Duration::from_millis(400), Duration::from_millis(100), || {
            reads += 1;
            Ok(None)
        })
        .unwrap();
        assert_eq!(found, None);
        assert!((2..=6).contains(&reads), "{reads} reads: the sleep paces them");
        let mut reads = 0;
        let found = poll_until(Duration::from_secs(5), Duration::from_millis(100), || {
            reads += 1;
            Ok((reads == 3).then_some("receipt"))
        })
        .unwrap();
        assert_eq!((found, reads), (Some("receipt"), 3));
    }

    #[test]
    fn statuses_map_to_exit_codes() {
        for (status, code) in [("accepted", 0), ("denied", 2), ("failed", 2), ("stopped", 3), ("weird", 2)] {
            assert_eq!(Outcome::from_status(status).code(), code, "{status}");
        }
        assert_eq!(Outcome::Timeout.code(), 4);
    }
}
