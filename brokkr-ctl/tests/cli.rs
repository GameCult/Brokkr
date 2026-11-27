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
        payload: serde_json::to_vec(payload).unwrap(),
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
    let payload: Value = serde_json::from_slice(&intent.payload).unwrap();
    assert_eq!(
        payload,
        json!({"schema": INTENT, "commandId": id, "action": "createObject", "requestedBy": "nibu/hands",
               "note": "a cube", "objectType": "MESH", "location": [0, 0, 1]})
    );
    assert!(envelopes.iter().any(|e| e.key == "blender/receipts/seed"), "other records survive the write");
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
