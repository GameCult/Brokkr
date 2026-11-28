//! The Blender action table, embedded: `send --help` is built from it and `send` refuses an intent it
//! refuses. The owner is the add-on's `actions.json` (schema brokkr.blender.actions.v0); this module reads
//! it as data and implements the same vocabulary and message text as `action_table.py`, pinned to it by
//! the shared fixture `surfaces/blender/tests/action_cases.json`. Anything that reaches the store is still
//! decided by the add-on. Host add-ons' rows (`brokkr.blender.host_actions.v0`) are not embedded: they come
//! from the add-on's host snapshot (`hostActions`), are searched after the built-ins, and are pinned by
//! `surfaces/blender/tests/host_action_cases.json`; a stale snapshot can only make ctl refuse early.

use serde_json::{Map, Value};
use std::sync::LazyLock;

const TABLE_JSON: &str = include_str!("../../surfaces/blender/brokkr_bridge/actions.json");

static TABLE: LazyLock<Value> =
    LazyLock::new(|| serde_json::from_str(TABLE_JSON).expect("actions.json is valid JSON"));

pub fn table() -> &'static Value {
    &TABLE
}

fn actions() -> &'static [Value] {
    table()["actions"].as_array().map_or(&[], Vec::as_slice)
}

/// The built-in row of that name, else the first host row of that name.
fn entry<'a>(name: &str, host: &'a [Value]) -> Option<&'a Value> {
    actions()
        .iter()
        .chain(host)
        .find(|a| a["name"] == name)
}

/// The names brokkr-ctl writes itself: `--set` cannot name them, and the table does not validate them.
pub fn envelope() -> Vec<&'static str> {
    table()["envelope"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .collect()
}

fn type_words(kind: &str) -> &'static str {
    match kind {
        "string" => "a string",
        "number" => "a finite number",
        "integer" => "a whole number",
        "boolean" => "true or false",
        "array" => "an array",
        "object" => "an object",
        _ => "a value",
    }
}

fn join(items: &Value) -> String {
    items
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
        .collect::<Vec<_>>()
        .join(", ")
}

/// A bound as messages and help print it: whole values without a fraction, others as the shortest digits.
pub fn number_text(value: f64) -> String {
    if value == value.trunc() {
        format!("{}", value as i128)
    } else {
        format!("{value}")
    }
}

/// Refuses an intent the table refuses, with the add-on's message; nothing is normalized (the add-on fills defaults).
pub fn validate(command: &Map<String, Value>, host: &[Value]) -> Result<(), String> {
    let action = command.get("action").and_then(Value::as_str).unwrap_or("");
    let Some(row) = entry(action, host) else {
        return Err(format!("Unsupported Blender command action: {action}"));
    };
    let present: Map<String, Value> = command
        .iter()
        .filter(|(_, v)| !v.is_null())
        .map(|(k, v)| (k.clone(), v.clone()))
        .collect();
    fields(
        row["fields"].as_array().map_or(&[], Vec::as_slice),
        &present,
        None,
        action,
        &envelope(),
    )
}

fn fields(
    specs: &[Value],
    values: &Map<String, Value>,
    parent: Option<&str>,
    whole: &str,
    skip: &[&str],
) -> Result<(), String> {
    let declared: Vec<&str> = specs.iter().filter_map(|s| s["name"].as_str()).collect();
    let mut unknown: Vec<&String> = values
        .keys()
        .filter(|k| !skip.contains(&k.as_str()) && !declared.contains(&k.as_str()))
        .collect();
    unknown.sort();
    if let Some(key) = unknown.first() {
        let listed = if declared.is_empty() {
            "none".to_string()
        } else {
            declared.join(", ")
        };
        return Err(format!(
            "{whole} has no field '{key}'; its fields: {listed}."
        ));
    }
    for spec in specs {
        let name = spec["name"].as_str().unwrap_or("");
        let path = parent.map_or_else(|| name.to_string(), |p| format!("{p}.{name}"));
        let Some(value) = values.get(name) else {
            if spec["required"] == true {
                return Err(format!("{path} is required."));
            }
            continue;
        };
        if let Some(only) = spec.get("only") {
            let sibling = only["field"].as_str().and_then(|f| values.get(f));
            let allowed = only["in"].as_array().map_or(&[][..], Vec::as_slice);
            if !sibling.is_some_and(|v| allowed.contains(v)) {
                return Err(format!(
                    "{path} applies only when {} is one of {}.",
                    only["field"].as_str().unwrap_or(""),
                    join(&only["in"])
                ));
            }
        }
        check_value(spec, value, &path)?;
    }
    Ok(())
}

fn check_value(spec: &Value, value: &Value, path: &str) -> Result<(), String> {
    let kind = spec["type"].as_str().unwrap_or("");
    match kind {
        "any" => {}
        "number" | "integer" => check_number(spec, value, path, kind)?,
        "string" => {
            let Some(text) = value.as_str() else {
                return Err(format!("{path} must be {}.", type_words(kind)));
            };
            if let Some(allowed) = spec.get("enum") {
                if !allowed
                    .as_array()
                    .is_some_and(|list| list.iter().any(|e| e.as_str() == Some(text)))
                {
                    return Err(format!("{path} must be one of {}.", join(allowed)));
                }
            } else {
                check_string(spec, text, path)?;
            }
        }
        "boolean" => {
            if !value.is_boolean() {
                return Err(format!("{path} must be {}.", type_words(kind)));
            }
        }
        "array" => {
            let Some(items) = value.as_array() else {
                return Err(format!("{path} must be {}.", type_words(kind)));
            };
            if spec["minItems"]
                .as_u64()
                .is_some_and(|n| (items.len() as u64) < n)
            {
                return Err(format!(
                    "{path} must have at least {} items.",
                    spec["minItems"]
                ));
            }
            if spec["maxItems"]
                .as_u64()
                .is_some_and(|n| (items.len() as u64) > n)
            {
                return Err(format!(
                    "{path} must have at most {} items.",
                    spec["maxItems"]
                ));
            }
            let item_spec = &spec["items"];
            for (index, item) in items.iter().enumerate() {
                if item.is_null() {
                    return Err(format!(
                        "{path}[{index}] must be {}.",
                        type_words(item_spec["type"].as_str().unwrap_or(""))
                    ));
                }
                check_value(item_spec, item, &format!("{path}[{index}]"))?;
            }
        }
        "object" => {
            let Some(map) = value.as_object() else {
                return Err(format!("{path} must be {}.", type_words(kind)));
            };
            if let Some(properties) = spec["properties"].as_array() {
                let present: Map<String, Value> = map
                    .iter()
                    .filter(|(_, v)| !v.is_null())
                    .map(|(k, v)| (k.clone(), v.clone()))
                    .collect();
                fields(properties, &present, Some(path), path, &[])?;
            }
        }
        _ => {}
    }
    Ok(())
}

fn check_number(spec: &Value, value: &Value, path: &str, kind: &str) -> Result<(), String> {
    let wrong = || format!("{path} must be {}.", type_words(kind));
    let Value::Number(number) = value else {
        return Err(wrong());
    };
    let x = number
        .as_f64()
        .filter(|x| x.is_finite())
        .ok_or_else(wrong)?;
    if kind == "integer" && !(number.is_i64() || number.is_u64() || x == x.trunc()) {
        return Err(wrong());
    }
    let (min, max) = (
        spec["minimum"].as_f64().unwrap_or(f64::MIN),
        spec["maximum"].as_f64().unwrap_or(f64::MAX),
    );
    if x < min || x > max {
        return Err(format!(
            "{path} must be between {} and {}.",
            number_text(min),
            number_text(max)
        ));
    }
    Ok(())
}

fn check_string(spec: &Value, text: &str, path: &str) -> Result<(), String> {
    let length = text.chars().count() as u64;
    if spec["minLength"].as_u64().is_some_and(|n| length < n) {
        return Err(format!(
            "{path} must have at least {} characters.",
            spec["minLength"]
        ));
    }
    if spec["maxLength"].as_u64().is_some_and(|n| length > n) {
        return Err(format!(
            "{path} must have at most {} characters.",
            spec["maxLength"]
        ));
    }
    if let Some(name) = spec["chars"].as_str() {
        let set = &table()["charsets"][name];
        let allowed = set["allowed"].as_str().unwrap_or("");
        if text.chars().any(|c| !allowed.contains(c)) {
            return Err(format!(
                "{path} may contain only {}.",
                set["text"].as_str().unwrap_or("")
            ));
        }
    }
    if let Some(prefixes) = spec["prefixes"].as_array() {
        let fits = prefixes
            .iter()
            .filter_map(Value::as_str)
            .any(|p| text.starts_with(p) && text.chars().count() > p.chars().count());
        if !fits {
            return Err(format!(
                "{path} must start with one of {} and have at least one more character.",
                join(&spec["prefixes"])
            ));
        }
    }
    for part in spec["forbid"]
        .as_array()
        .into_iter()
        .flatten()
        .filter_map(Value::as_str)
    {
        if text.contains(part) {
            return Err(format!("{path} may not contain '{part}'."));
        }
    }
    Ok(())
}

/// The actions section of `send --help`: every action with its fields, built from the table.
pub fn help() -> String {
    help_rows(actions())
}

/// The help body for any rows: the built-ins, or the host rows a snapshot carries.
pub fn help_rows(rows: &[Value]) -> String {
    let mut text = String::new();
    for action in rows {
        text.push_str(&format!(
            "  {}: {}\n",
            action["name"].as_str().unwrap_or(""),
            action["doc"].as_str().unwrap_or("")
        ));
        field_lines(
            &mut text,
            action["fields"].as_array().map_or(&[], Vec::as_slice),
            6,
        );
    }
    text
}

fn field_lines(text: &mut String, specs: &[Value], indent: usize) {
    for spec in specs {
        let mut line = format!(
            "{}{}: {}",
            " ".repeat(indent),
            spec["name"].as_str().unwrap_or(""),
            describe(spec)
        );
        if spec["required"] == true {
            line.push_str(", required");
        }
        if let Some(default) = spec.get("default") {
            line.push_str(&format!(", default {default}"));
        }
        if let Some(only) = spec.get("only") {
            line.push_str(&format!(
                ", only when {} is {}",
                only["field"].as_str().unwrap_or(""),
                join(&only["in"]).replace(", ", "|")
            ));
        }
        if let Some(doc) = spec["doc"].as_str() {
            line.push_str(&format!("  ({doc})"));
        }
        text.push_str(&line);
        text.push('\n');
        if let Some(properties) = spec["items"]["properties"].as_array() {
            field_lines(text, properties, indent + 4);
        }
    }
}

fn describe(spec: &Value) -> String {
    let kind = spec["type"].as_str().unwrap_or("");
    let mut parts = vec![match kind {
        "any" => "json".to_string(),
        "boolean" => "bool".to_string(),
        other => other.to_string(),
    }];
    if let Some(values) = spec.get("enum") {
        parts.push(join(values).replace(", ", "|"));
    }
    if let (Some(min), Some(max)) = (spec["minimum"].as_f64(), spec["maximum"].as_f64()) {
        parts.push(format!("{}..{}", number_text(min), number_text(max)));
    }
    if spec.get("minLength").is_some() || spec.get("maxLength").is_some() {
        let min = spec["minLength"].as_u64().unwrap_or(0);
        parts.push(match spec["maxLength"].as_u64() {
            Some(max) => format!("{min}..{max} characters"),
            None => format!("at least {min} characters"),
        });
    }
    if let Some(name) = spec["chars"].as_str() {
        parts.push(
            table()["charsets"][name]["text"]
                .as_str()
                .unwrap_or("")
                .to_string(),
        );
    }
    if spec.get("prefixes").is_some() {
        parts.push(format!(
            "starts with {}",
            join(&spec["prefixes"]).replace(", ", "|")
        ));
    }
    if spec.get("forbid").is_some() {
        parts.push(format!(
            "without {}",
            join(&spec["forbid"]).replace(", ", "|")
        ));
    }
    if kind == "array" {
        let (min, max) = (spec["minItems"].as_u64(), spec["maxItems"].as_u64());
        let count = match (min, max) {
            (Some(a), Some(b)) if a == b => format!("{a} items"),
            (Some(a), Some(b)) => format!("{a}..{b} items"),
            (Some(a), None) => format!("at least {a} items"),
            (None, Some(b)) => format!("at most {b} items"),
            (None, None) => String::new(),
        };
        parts.push(format!("[{}]", describe(&spec["items"])));
        if !count.is_empty() {
            parts.push(count);
        }
    }
    parts.join(" ")
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The same cases the add-on's test_action_table runs through action_table.py: one table, two
    /// interpreters, one set of messages.
    #[test]
    fn the_parity_fixture_yields_the_add_ons_messages() {
        let cases: Vec<Value> = serde_json::from_str(include_str!(
            "../../surfaces/blender/tests/action_cases.json"
        ))
        .unwrap();
        assert!(cases.len() > 200, "{} cases", cases.len());
        let mut wrong = Vec::new();
        for case in &cases {
            let mut command = case["fields"].as_object().unwrap().clone();
            command.insert("action".into(), case["action"].clone());
            let got = validate(&command, &[]).err().unwrap_or_else(|| "ok".to_string());
            if Some(got.as_str()) != case["expect"].as_str() {
                wrong.push(format!(
                    "{} {} expected {} got {got}",
                    case["action"], case["fields"], case["expect"]
                ));
            }
        }
        assert!(
            wrong.is_empty(),
            "{} of {} differ:\n{}",
            wrong.len(),
            cases.len(),
            wrong.join("\n")
        );
    }

    /// The host rows a fixture add-on publishes, run through the same validator as the add-on's
    /// HostTableTests: one set of messages for host rows too.
    #[test]
    fn the_host_parity_fixture_yields_the_add_ons_messages() {
        let file: Value = serde_json::from_str(include_str!(
            "../../surfaces/blender/tests/fixtures/brokkr_host_fixture/brokkr_actions.json"
        ))
        .unwrap();
        let host = file["actions"].as_array().unwrap().clone();
        let cases: Vec<Value> = serde_json::from_str(include_str!(
            "../../surfaces/blender/tests/host_action_cases.json"
        ))
        .unwrap();
        assert!(cases.len() >= 15, "{} cases", cases.len());
        let mut wrong = Vec::new();
        for case in &cases {
            let mut command = case["fields"].as_object().unwrap().clone();
            command.insert("action".into(), case["action"].clone());
            let got = validate(&command, &host)
                .err()
                .unwrap_or_else(|| "ok".to_string());
            if Some(got.as_str()) != case["expect"].as_str() {
                wrong.push(format!(
                    "{} {} expected {} got {got}",
                    case["action"], case["fields"], case["expect"]
                ));
            }
        }
        assert!(wrong.is_empty(), "{}", wrong.join("\n"));
        // Without the snapshot's rows the same host action is unsupported: ctl never invents rows.
        let mut command = Map::new();
        command.insert("action".into(), "brokkr_host_fixture.report".into());
        assert_eq!(
            validate(&command, &[]).unwrap_err(),
            "Unsupported Blender command action: brokkr_host_fixture.report"
        );
    }

    #[test]
    fn a_non_string_action_is_unsupported_and_the_envelope_is_the_tables() {
        let mut command = Map::new();
        command.insert("action".into(), Value::from(3));
        assert_eq!(
            validate(&command, &[]).unwrap_err(),
            "Unsupported Blender command action: "
        );
        assert_eq!(
            envelope(),
            ["schema", "commandId", "action", "requestedBy", "note"]
        );
    }

    #[test]
    fn numbers_print_the_way_the_add_on_prints_them() {
        for (value, text) in [
            (0.0, "0"),
            (4.0, "4"),
            (1e7, "10000000"),
            (0.001, "0.001"),
            (0.0001, "0.0001"),
            (1e9, "1000000000"),
            (-1e9, "-1000000000"),
        ] {
            assert_eq!(number_text(value), text);
        }
    }
}
