//! brokkr-ctl against a real single-file store, read back through cultcache-rs.

use cultcache_rs::{CacheBackingStore, CultCacheEnvelope, SingleFileMessagePackBackingStore};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

const INTENT: &str = "brokkr.blender.command_intent.v0";
const RECEIPT: &str = "brokkr.blender.command_receipt.v0";

fn envelope(schema: &str, key: &str, payload: &Value) -> CultCacheEnvelope {
    CultCacheEnvelope {
        key: key.to_string(),
        r#type: schema.to_string(),
        payload: rmp_serde::to_vec(payload).unwrap(),
        stored_at: "2026-11-27T00:00:00.000000+00:00".to_string(),
        schema_id: Some(schema.to_string()),
    }
}

/// A store the way the add-on leaves it: a file that already exists, holding other records.
fn store_with_receipts(dir: &Path, statuses: &[(&str, &str)]) -> PathBuf {
    let path = dir.join("blender-editor.ccmp");
    let mut store = SingleFileMessagePackBackingStore::new(&path);
    for (id, status) in statuses {
        let receipt = json!({"schema": RECEIPT, "commandId": id, "status": status, "observedAt": "2026-11-27T00:00:00+00:00"});
        store
            .push(&envelope(RECEIPT, &format!("blender/receipts/{id}"), &receipt))
            .unwrap();
    }
    path
}

fn ctl(store: &Path, args: &[&str], instance: Option<&str>) -> Output {
    let mut command = Command::new(env!("CARGO_BIN_EXE_brokkr-ctl"));
    command
        .arg("blender")
        .args(args)
        .arg("--store")
        .arg(store)
        .env_remove("BROKKR_AGENT")
        .env_remove("BROKKR_BLENDER_STORE")
        .env_remove("EUREKA_INSTANCE");
    if let Some(instance) = instance {
        command.env("EUREKA_INSTANCE", instance);
    }
    command.output().unwrap()
}

fn stdout(output: &Output) -> String {
    String::from_utf8_lossy(&output.stdout).into_owned()
}

#[test]
fn send_writes_a_pullable_intent() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let output = ctl(
        &path,
        &["send", "createObject", "--set", "objectType=\"MESH\"", "--set", "location=[0,0,1]", "--note", "a cube", "--agent", "hands", "--no-wait"],
        Some("nibu"),
    );
    assert_eq!(output.status.code(), Some(0), "{}", String::from_utf8_lossy(&output.stderr));
    let id = stdout(&output).trim().strip_prefix("commandId: ").unwrap().to_string();
    assert_eq!(id.len(), 32);

    let envelopes = SingleFileMessagePackBackingStore::new(&path).pull_all().unwrap();
    let intent = envelopes
        .iter()
        .find(|e| e.key == format!("blender/commands/{id}"))
        .expect("intent key");
    assert_eq!(intent.r#type, INTENT);
    assert_eq!(intent.schema_id.as_deref(), Some(INTENT));
    let payload: Value = cultcache_rs::decode_payload(&intent.payload).unwrap();
    assert_eq!(
        payload,
        json!({"schema": INTENT, "commandId": id, "action": "createObject", "requestedBy": "nibu/hands",
               "note": "a cube", "objectType": "MESH", "location": [0, 0, 1]})
    );
    assert!(envelopes.iter().any(|e| e.key == "blender/receipts/seed"), "other records survive the write");
}

/// `look` is `send look`: one intent, no fields, the same receipt wait.
#[test]
fn look_sends_the_look_action_and_prints_the_receipts_look_path() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let output = ctl(&path, &["look", "--agent", "hands", "--note", "checking the view", "--no-wait"], Some("nibu"));
    assert_eq!(output.status.code(), Some(0), "{}", String::from_utf8_lossy(&output.stderr));
    let id = stdout(&output).trim().strip_prefix("commandId: ").unwrap().to_string();
    let envelopes = SingleFileMessagePackBackingStore::new(&path).pull_all().unwrap();
    let intent = envelopes.iter().find(|e| e.key == format!("blender/commands/{id}")).expect("intent key");
    let payload: Value = cultcache_rs::decode_payload(&intent.payload).unwrap();
    assert_eq!(
        payload,
        json!({"schema": INTENT, "commandId": id, "action": "look", "requestedBy": "nibu/hands",
               "note": "checking the view"})
    );
    // the add-on's receipt for it prints like any other: lookPath and the perception fields are plain lines
    let mut store = SingleFileMessagePackBackingStore::new(&path);
    let receipt = json!({"schema": RECEIPT, "commandId": id, "status": "accepted", "lookPath": "C:/out/look/x.png",
                         "humanEditSeq": 3, "editSelection": [{"name": "Cube", "vertices": [0, 2]}]});
    store.push(&envelope(RECEIPT, &format!("blender/receipts/{id}"), &receipt)).unwrap();
    let waited = ctl(&path, &["wait", &id, "--timeout", "5"], None);
    assert_eq!(waited.status.code(), Some(0));
    let text = stdout(&waited);
    assert!(text.contains("lookPath: C:/out/look/x.png"), "{text}");
    assert!(text.contains("humanEditSeq: 3") && text.contains("\"vertices\":[0,2]"), "{text}");
}

#[test]
fn look_takes_no_fields_and_no_second_action() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    for extra in [vec!["--set", "x=1"], vec!["createObject"]] {
        let mut args = vec!["look", "--agent", "hands", "--no-wait"];
        args.extend(extra.iter());
        assert_eq!(ctl(&path, &args, Some("nibu")).status.code(), Some(1), "{extra:?}");
    }
    let store = SingleFileMessagePackBackingStore::new(&path).pull_all().unwrap();
    assert!(!store.iter().any(|e| e.key.starts_with("blender/commands/")), "a refused look writes nothing");
}

#[test]
fn the_group_help_names_look() {
    let output = Command::new(env!("CARGO_BIN_EXE_brokkr-ctl")).args(["blender", "--help"]).output().unwrap();
    assert!(stdout(&output).contains("look"));
}

#[test]
fn an_intent_without_instance_or_agent_is_refused_and_writes_nothing() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let before = std::fs::read(&path).unwrap();
    for (instance, agent) in [(None, Some("hands")), (Some("nibu"), None), (None, None), (Some(" "), Some("hands"))] {
        let mut args = vec!["send", "createObject", "--no-wait"];
        if let Some(agent) = agent {
            args.extend(["--agent", agent]);
        }
        let output = ctl(&path, &args, instance);
        assert_eq!(output.status.code(), Some(1), "{instance:?} {agent:?}");
    }
    assert_eq!(std::fs::read(&path).unwrap(), before);
}

#[test]
fn a_missing_store_is_not_created() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("nope.ccmp");
    let output = ctl(&path, &["send", "createObject", "--agent", "hands", "--no-wait"], Some("nibu"));
    assert_eq!(output.status.code(), Some(1));
    assert!(!path.exists());
}

#[test]
fn wait_matches_the_exact_receipt_key() {
    let dir = tempfile::tempdir().unwrap();
    // receipts whose keys merely end with, or start with, the waited id are other commands' receipts
    let path = store_with_receipts(dir.path(), &[("xr1", "accepted"), ("r1x", "accepted")]);
    let output = ctl(&path, &["wait", "r1", "--timeout", "0.3"], None);
    assert_eq!(output.status.code(), Some(4), "{}", stdout(&output));
    assert!(stdout(&output).contains("status: timeout"));
}

/// Exit 4 is two situations the sender must tell apart: the intent was never claimed (still in the queue, not run),
/// or Blender claimed it (deleted it from the queue) and no receipt landed (it may have run).
#[test]
fn a_timeout_says_whether_the_intent_is_still_queued_or_was_claimed() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let sent = ctl(&path, &["send", "createObject", "--agent", "hands", "--timeout", "0.3"], Some("nibu"));
    assert_eq!(sent.status.code(), Some(4));
    let text = stdout(&sent);
    assert!(text.contains("status: timeout") && text.contains("still queued") && text.contains("it has not run"), "{text}");
    let id = text.lines().find_map(|l| l.strip_prefix("commandId: ")).unwrap().to_string();
    // Blender claims it: the intent leaves the queue, and no receipt is written
    let mut store = SingleFileMessagePackBackingStore::new(&path);
    let queued = store.pull_all().unwrap().into_iter().find(|e| e.key == format!("blender/commands/{id}")).unwrap();
    store.delete(&queued).unwrap();
    let waited = ctl(&path, &["wait", &id, "--timeout", "0.3"], None);
    assert_eq!(waited.status.code(), Some(4));
    let text = stdout(&waited);
    assert!(text.contains("claimed the intent but wrote no receipt") && text.contains("may or may not have run"), "{text}");
}

#[test]
fn exit_code_follows_the_receipt() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(
        dir.path(),
        &[("a", "accepted"), ("d", "denied"), ("f", "failed"), ("s", "stopped")],
    );
    for (id, code) in [("a", 0), ("d", 2), ("f", 2), ("s", 3)] {
        let output = ctl(&path, &["wait", id, "--timeout", "5"], None);
        assert_eq!(output.status.code(), Some(code), "{id}");
        assert!(stdout(&output).contains(&format!("commandId: {id}")));
    }
    let output = ctl(&path, &["wait", "missing", "--timeout", "0.3"], None);
    assert_eq!(output.status.code(), Some(4));
    assert!(stdout(&output).contains("status: timeout"));
}

#[test]
fn receipts_lists_the_last_n_oldest_first() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted"), ("b", "failed")]);
    let output = ctl(&path, &["receipts"], None);
    assert_eq!(output.status.code(), Some(0));
    let text = stdout(&output);
    assert!(text.contains("commandId: a") && text.contains("commandId: b"));
    let one = ctl(&path, &["receipts", "--last", "1"], None);
    assert!(!stdout(&one).contains("commandId: a"));
}

#[test]
fn status_without_a_snapshot_is_a_store_error() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    assert_eq!(ctl(&path, &["status"], None).status.code(), Some(1));
}

#[test]
fn send_help_lists_the_actions() {
    let output = Command::new(env!("CARGO_BIN_EXE_brokkr-ctl"))
        .args(["blender", "send", "--help"])
        .output()
        .unwrap();
    let text = stdout(&output);
    for action in ["createObject", "renderStill", "setModifierInput", "exportGltf"] {
        assert!(text.contains(action), "{action}");
    }
}

fn envelope_at(schema: &str, key: &str, payload: &Value) -> CultCacheEnvelope {
    envelope(schema, key, payload)
}

fn push(path: &Path, entries: &[CultCacheEnvelope]) {
    let mut store = SingleFileMessagePackBackingStore::new(path);
    for entry in entries {
        store.push(entry).unwrap();
    }
}

#[test]
fn intents_sent_in_order_sort_in_send_order() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let mut sent = Vec::new();
    for _ in 0..8 {
        let output = ctl(&path, &["send", "createObject", "--agent", "hands", "--no-wait"], Some("nibu"));
        assert_eq!(output.status.code(), Some(0));
        sent.push(format!("blender/commands/{}", stdout(&output).trim().strip_prefix("commandId: ").unwrap()));
    }
    let mut sorted = sent.clone();
    sorted.sort();
    assert_eq!(sent, sorted, "the add-on drains by sorted key");
}

#[test]
fn an_absurd_timeout_is_a_usage_error_not_a_panic() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    for value in ["1e300", "inf", "nan", "-1", "abc"] {
        let output = ctl(&path, &["wait", "x", "--timeout", value], None);
        assert_eq!(output.status.code(), Some(1), "{value}");
    }
}

#[test]
fn help_words_as_option_values_do_not_swallow_the_command() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    let output = ctl(
        &path,
        &["send", "createObject", "--note", "-h", "--agent", "--help", "--no-wait"],
        Some("nibu"),
    );
    assert_eq!(output.status.code(), Some(0), "{}", String::from_utf8_lossy(&output.stderr));
    let id = stdout(&output).trim().strip_prefix("commandId: ").unwrap().to_string();
    let found = SingleFileMessagePackBackingStore::new(&path).pull_all().unwrap();
    let intent = found.iter().find(|e| e.key == format!("blender/commands/{id}")).unwrap();
    let payload: Value = cultcache_rs::decode_payload(&intent.payload).unwrap();
    assert_eq!(payload["note"], "-h");
    assert_eq!(payload["requestedBy"], "nibu/--help");
    // a real help flag still prints help and sends nothing
    let help = ctl(&path, &["send", "createObject", "--help"], Some("nibu"));
    assert_eq!(help.status.code(), Some(0));
    assert!(stdout(&help).contains("actions:"));
}

#[test]
fn a_relative_store_path_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    let output = Command::new(env!("CARGO_BIN_EXE_brokkr-ctl"))
        .current_dir(dir.path())
        .args(["blender", "receipts", "--store", path.file_name().unwrap().to_str().unwrap()])
        .output()
        .unwrap();
    assert_eq!(output.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&output.stderr).contains("absolute"));
}

#[test]
fn a_symlinked_store_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    let link = dir.path().join("link.ccmp");
    #[cfg(windows)]
    let made = std::os::windows::fs::symlink_file(&path, &link);
    #[cfg(unix)]
    let made = std::os::unix::fs::symlink(&path, &link);
    if made.is_err() {
        eprintln!("skipped: no symlink privilege");
        return;
    }
    assert_eq!(ctl(&link, &["receipts"], None).status.code(), Some(1));
}

#[test]
fn a_hard_linked_store_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("a", "accepted")]);
    let link = dir.path().join("second-name.ccmp");
    std::fs::hard_link(&path, &link).unwrap();
    let before = std::fs::read(&path).unwrap();
    for name in [&path, &link] {
        let output = ctl(name, &["send", "createObject", "--agent", "hands", "--no-wait"], Some("nibu"));
        assert_eq!(output.status.code(), Some(1), "{}", name.display());
        assert!(String::from_utf8_lossy(&output.stderr).contains("hard link"));
    }
    assert_eq!(std::fs::read(&path).unwrap(), before);
}

#[test]
fn the_timeout_cap_is_one_day_inclusive() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[]);
    // --help returns after parsing, so a legal timeout does not wait
    let at_cap = ctl(&path, &["send", "createObject", "--help", "--timeout", "86400"], None);
    assert_eq!(at_cap.status.code(), Some(0));
    let over = ctl(&path, &["send", "createObject", "--help", "--timeout", "86400.5"], None);
    assert_eq!(over.status.code(), Some(1));
}

#[test]
fn short_help_is_a_flag() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[]);
    let output = ctl(&path, &["send", "createObject", "-h"], Some("nibu"));
    assert_eq!(output.status.code(), Some(0));
    assert!(stdout(&output).contains("actions:"));
    let group = ctl(&path, &["receipts", "-h"], None);
    assert!(stdout(&group).contains("brokkr-ctl blender:"));
}

#[test]
fn receipts_only_come_from_the_receipt_keys_and_type() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("real", "accepted")]);
    let fake = json!({"commandId": "fake", "status": "accepted"});
    push(
        &path,
        &[
            envelope_at(RECEIPT, "elsewhere/fake", &fake),
            envelope_at(INTENT, "blender/receipts/wrongtype", &fake),
            envelope_at(RECEIPT, "nested/blender/receipts/fake2", &fake),
        ],
    );
    let listed = stdout(&ctl(&path, &["receipts"], None));
    assert!(listed.contains("commandId: real"));
    assert!(!listed.contains("fake"), "{listed}");
    let waited = ctl(&path, &["wait", "wrongtype", "--timeout", "0.3"], None);
    assert_eq!(waited.status.code(), Some(4));
}

#[test]
fn receipts_sort_by_observed_time_not_by_key() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[]);
    push(
        &path,
        &[
            envelope_at(RECEIPT, "blender/receipts/a", &json!({"commandId": "a", "observedAt": "2026-11-27T10:00:02+00:00"})),
            envelope_at(RECEIPT, "blender/receipts/b", &json!({"commandId": "b", "observedAt": "2026-11-27T10:00:01+00:00"})),
        ],
    );
    let text = stdout(&ctl(&path, &["receipts"], None));
    assert!(text.find("commandId: b").unwrap() < text.find("commandId: a").unwrap(), "{text}");
}

#[test]
fn status_prints_the_snapshot_summary() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[]);
    let snapshot = json!({"mode": "OBJECT", "activeScene": "Scene", "objectCount": 3, "selectedObjectNames": ["Cube"], "agentCommandsEnabled": false});
    push(&path, &[envelope_at("brokkr.blender.host_snapshot.v0", "blender/host/current", &snapshot)]);
    let output = ctl(&path, &["status"], None);
    assert_eq!(output.status.code(), Some(0));
    let text = stdout(&output);
    for line in ["mode: OBJECT", "activeScene: Scene", "objectCount: 3", "selectedObjectNames: [\"Cube\"]", "agentCommandsEnabled: false"] {
        assert!(text.contains(line), "{line} in {text}");
    }
}

fn table() -> Value {
    let path = Path::new(env!("CARGO_MANIFEST_DIR")).join("../surfaces/blender/brokkr_bridge/actions.json");
    serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
}

fn bound(value: &Value) -> String {
    let x = value.as_f64().unwrap();
    if x == x.trunc() { format!("{}", x as i64) } else { format!("{x}") }
}

fn every_name(specs: &Value, out: &mut Vec<String>) {
    for spec in specs.as_array().unwrap() {
        out.push(spec["name"].as_str().unwrap().to_string());
        if let Some(values) = spec["enum"].as_array() {
            out.extend(values.iter().map(|v| v.as_str().unwrap().to_string()));
        }
        if let (Some(min), Some(max)) = (spec.get("minimum"), spec.get("maximum")) {
            out.push(format!("{}..{}", bound(min), bound(max)));
        }
        if let Some(items) = spec.get("items") {
            if let (Some(min), Some(max)) = (items.get("minimum"), items.get("maximum")) {
                out.push(format!("{}..{}", bound(min), bound(max)));
            }
            if let Some(properties) = items.get("properties") {
                every_name(properties, out);
            }
        }
    }
}

/// Help is the embedded table, not a copy: every action, field, enum value and bound in actions.json is
/// in `send --help`, and the help lists no action the table does not have.
#[test]
fn help_names_every_action_field_enum_value_and_bound_of_the_table() {
    let help = stdout(
        &Command::new(env!("CARGO_BIN_EXE_brokkr-ctl")).args(["blender", "send", "--help"]).output().unwrap(),
    );
    let table = table();
    let mut listed = Vec::new();
    for action in table["actions"].as_array().unwrap() {
        let name = action["name"].as_str().unwrap();
        assert!(help.lines().any(|l| l.starts_with(&format!("  {name}: "))), "help lacks {name}");
        let mut wanted = Vec::new();
        every_name(&action["fields"], &mut wanted);
        let section: Vec<&str> = help
            .lines()
            .skip_while(|l| !l.starts_with(&format!("  {name}: ")))
            .skip(1)
            .take_while(|l| l.starts_with("      "))
            .collect();
        let section = section.join("
");
        for word in wanted {
            assert!(section.contains(&word), "{name}: help lacks {word}
{section}");
        }
        listed.push(name.to_string());
    }
    for line in help.lines().filter(|l| l.starts_with("  ") && !l.starts_with("   ")) {
        let name = line.trim().split(':').next().unwrap();
        assert!(listed.iter().any(|a| a == name), "help lists unknown {name}");
    }
    assert!(help.contains("cameraType: string PERSP|ORTHO|PANO"), "{help}");
    assert!(help.contains("resolutionX: integer 4..16384"), "{help}");
}

#[test]
fn an_intent_the_table_refuses_exits_1_and_writes_nothing() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    let before = std::fs::read(&path).unwrap();
    let cases: [(&[&str], &str); 5] = [
        (&["send", "setCamera", "--set", "targetObjectName=\"Cam\"", "--set", "cameraType=\"CUSTOM\""], "cameraType must be one of PERSP, ORTHO, PANO."),
        (&["send", "renderStill", "--set", "outputPath=\"a.png\"", "--set", "resolutionX=2"], "resolutionX must be between 4 and 16384."),
        (&["send", "createObject", "--set", "bogus=1"], "createObject has no field 'bogus'"),
        (&["send", "runPython"], "Unsupported Blender command action: runPython"),
        (&["send", "deleteObject"], "targetObjectName is required."),
    ];
    for (args, message) in cases {
        let mut args = args.to_vec();
        args.extend(["--agent", "hands", "--no-wait"]);
        let output = ctl(&path, &args, Some("nibu"));
        assert_eq!(output.status.code(), Some(1), "{args:?}");
        assert!(String::from_utf8_lossy(&output.stderr).contains(message), "{args:?}: {}", String::from_utf8_lossy(&output.stderr));
        assert_eq!(std::fs::read(&path).unwrap(), before, "{args:?} wrote to the store");
    }
}

#[test]
fn a_json_payload_is_refused_not_guessed() {
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[]);
    let mut json_receipt = envelope(RECEIPT, "blender/receipts/j", &json!({"commandId": "j", "status": "accepted"}));
    json_receipt.payload = serde_json::to_vec(&json!({"commandId": "j", "status": "accepted"})).unwrap();
    push(&path, &[json_receipt]);
    let output = ctl(&path, &["wait", "j", "--timeout", "1"], None);
    assert_eq!(output.status.code(), Some(1));
}

/// A store whose snapshot carries the fixture add-on's rows the way the add-on publishes them, plus one refused file.
fn host_store(dir: &Path) -> PathBuf {
    let path = store_with_receipts(dir, &[("seed", "accepted")]);
    let file: Value = serde_json::from_str(include_str!(
        "../../surfaces/blender/tests/fixtures/brokkr_host_fixture/brokkr_actions.json"
    ))
    .unwrap();
    let rows: Vec<Value> = file["actions"]
        .as_array()
        .unwrap()
        .iter()
        .map(|row| {
            let mut row = row.clone();
            row["host"] = json!("brokkr_host_fixture");
            row
        })
        .collect();
    let snapshot = json!({
        "observedAt": "2026-11-28T10:00:00.000000+00:00", "mode": "OBJECT",
        "hostActions": rows,
        "hostActionErrors": [{"host": "broken_addon", "error": "brokkr_actions.json: host schema must be brokkr.blender.host_actions.v0"}],
    });
    push(&path, &[envelope_at("brokkr.blender.host_snapshot.v0", "blender/host/current", &snapshot)]);
    path
}

fn help_text(args: &[&str], store: Option<&Path>) -> String {
    let mut command = Command::new(env!("CARGO_BIN_EXE_brokkr-ctl"));
    command.arg("blender").args(args).env_remove("BROKKR_BLENDER_STORE");
    if let Some(store) = store {
        command.arg("--store").arg(store);
    }
    stdout(&command.output().unwrap())
}

#[test]
fn send_help_with_a_store_lists_the_host_rows_with_their_bounds() {
    let dir = tempfile::tempdir().unwrap();
    let path = host_store(dir.path());
    let text = help_text(&["send", "--help"], Some(&path));
    assert!(text.contains("host actions (published by the add-on at 2026-11-28T10:00:00.000000+00:00):"), "{text}");
    for needle in ["brokkr_host_fixture.add_empty", "size: number 0.1..10", "name: string", "brokkr_host_fixture.report"] {
        assert!(text.contains(needle), "{needle} in {text}");
    }
    assert!(!text.contains("brokkr_host_fixture.apply"), "human-only is absence");
    assert!(text.contains("createObject"), "the built-ins are still listed");
}

#[test]
fn send_help_without_a_store_says_host_actions_need_one_and_with_no_snapshot_says_so() {
    let text = help_text(&["send", "--help"], None);
    assert!(text.contains("host actions: add --store"), "{text}");
    assert!(text.contains("createObject"));
    let dir = tempfile::tempdir().unwrap();
    let path = store_with_receipts(dir.path(), &[("seed", "accepted")]);
    assert!(help_text(&["send", "--help"], Some(&path)).contains("the store holds no host snapshot yet"));
}

#[test]
fn a_host_intent_out_of_bounds_exits_1_and_leaves_the_store_byte_identical() {
    let dir = tempfile::tempdir().unwrap();
    let path = host_store(dir.path());
    let before = std::fs::read(&path).unwrap();
    let cases: [(&[&str], &str); 3] = [
        (&["send", "brokkr_host_fixture.add_empty", "--set", "name=\"E\"", "--set", "size=99"], "size must be between 0.1 and 10."),
        (&["send", "brokkr_host_fixture.add_empty"], "name is required."),
        (&["send", "brokkr_host_fixture.report", "--set", "x=1"], "has no field 'x'"),
    ];
    for (args, message) in cases {
        let mut args = args.to_vec();
        args.extend(["--agent", "hands", "--no-wait"]);
        let output = ctl(&path, &args, Some("nibu"));
        assert_eq!(output.status.code(), Some(1), "{args:?}");
        assert!(String::from_utf8_lossy(&output.stderr).contains(message), "{args:?}");
        assert_eq!(std::fs::read(&path).unwrap(), before, "{args:?} wrote to the store");
    }
}

#[test]
fn an_operator_left_out_of_the_file_is_unsupported_and_a_published_host_action_is_written() {
    let dir = tempfile::tempdir().unwrap();
    let path = host_store(dir.path());
    let before = std::fs::read(&path).unwrap();
    let output = ctl(&path, &["send", "brokkr_host_fixture.apply", "--agent", "hands", "--no-wait"], Some("nibu"));
    assert_eq!(output.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&output.stderr).contains("Unsupported Blender command action: brokkr_host_fixture.apply"));
    assert_eq!(std::fs::read(&path).unwrap(), before);
    let sent = ctl(&path, &["send", "brokkr_host_fixture.add_empty", "--set", "name=\"E\"", "--set", "size=2", "--agent", "hands", "--no-wait"], Some("nibu"));
    assert_eq!(sent.status.code(), Some(0), "{}", String::from_utf8_lossy(&sent.stderr));
    let id = stdout(&sent).trim().strip_prefix("commandId: ").unwrap().to_string();
    let store = SingleFileMessagePackBackingStore::new(&path);
    let intent = store.pull_all().unwrap().into_iter().find(|e| e.key == format!("blender/commands/{id}")).unwrap();
    let value: Value = rmp_serde::from_slice(&intent.payload).unwrap();
    assert_eq!((value["action"].as_str(), value["size"].as_i64()), (Some("brokkr_host_fixture.add_empty"), Some(2)));
}

#[test]
fn status_names_the_host_actions_and_each_refused_file_and_a_multiline_result_prints_indented() {
    let dir = tempfile::tempdir().unwrap();
    let path = host_store(dir.path());
    let text = stdout(&ctl(&path, &["status"], None));
    assert!(text.contains("hostActions: brokkr_host_fixture.add_empty, brokkr_host_fixture.report"), "{text}");
    assert!(text.contains("hostActionErrors: broken_addon: brokkr_actions.json: host schema must be"), "{text}");
    push(
        &path,
        &[envelope_at(RECEIPT, "blender/receipts/h", &json!({"commandId": "h", "status": "accepted", "hostResult": "objects: 3\nscenes: 1", "observedAt": "2026-11-28T10:00:01+00:00"}))],
    );
    let receipt = stdout(&ctl(&path, &["wait", "h"], None));
    assert!(receipt.contains("hostResult:\n  objects: 3\n  scenes: 1\n"), "{receipt}");
}
