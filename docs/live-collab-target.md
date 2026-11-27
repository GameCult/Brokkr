# Brokkr live collaboration: target

Campaign `brokkr-live` (Nibu's mind). Working branch `nibu/live-collab-target`, base
`origin/main` 5e279b2. This document holds the rationale, the design truths the
campaign produces, and the identity, lifecycle and authority table. The typed
`target` in the mind holds the labelled invariants and the not-in-scope list; the
text below is their source.

## Why

Operator, 2026-11-27: Brokkr "is meant to give an agent hands into the same Blender
scene I'm looking at, enabling live collaboration work". Brokkr already runs inside
her live Blender: a `depsgraph_update_post` handler publishes a host snapshot and a
persistent 1 s `bpy.app.timers` callback drains command intents
(`surfaces/blender/brokkr_bridge/__init__.py:610-647`, `:668-671`). What it lacks is
everything that makes two people in one scene a collaboration rather than a remote
control:

- an agent edit is not an undo step (research `nibu-body:research:blender-live-collab.brokkr-undo`);
- nobody can tell who made an edit: the Blender side reads no `requestedBy`
  (`.brokkr-attribution-gate`);
- the human cannot stop an agent except by unticking a preference, and a queued intent
  still runs if she ticks it back;
- the agent sees names and counts, not the viewport and not the Edit Mode selection
  (`.brokkr-perception`);
- nothing stops an agent intent planned against an old scene from overwriting what she
  did since;
- the agent has no hands: `brokkr-ctl` has no source (`.brokkr-no-agent-surface`).

Its strengths stay: typed, validated actions with no free-form Python, path
confinement, loopback bind and an optional session token (`.brokkr-security`).

## Prior art the design stands on

- **mcp-for-blender's `UserEditRecorder`** (`.mcp4b-human-edits`): buffers human
  operator and undo/redo events with `undo_post`/`redo_post` handlers, attributes events
  during an agent command to the agent, and hands the agent the human's activity before
  its next action. We take the idea (the agent learns what the human did) and drop the
  trajectory log: the snapshot carries per-object human-edit sequence numbers instead.
- **blender-copilot** (`.copilot-undo-cancel`): one undo step per agent turn, a Stop
  button, visible turns and an undo receipt, no approval gate. Its Stop cannot interrupt
  a blocking native call. We take all four and accept the same limit.
- **Multi-User** (`.humans-multiuser`) and the paid collab add-ons (`.humans-others`):
  presence of the other party in the 3D view, rights and object locks. We take presence
  as a panel, derived from intents and receipts; human-to-human replication is theirs,
  not ours.
- **Blender Lab MCP and mcp-for-blender** (`.lab-official`, `.mcp4b-perception-safe`):
  viewport screenshots as perception; arbitrary code with a weak or default-off
  sandbox, and no undo. The perception we copy; the code path is fork Q1.
- **ceeyang/blender_mcp** (`.ceeyang-159`): 159 typed tools, every write undoable. The
  existence proof that a typed vocabulary can be wide.
- The brush-tree campaign's `one-commit-primitive` (Libby's mind): a stale base is
  refused, never merged. The conflict rule below is the same rule applied to a live scene.

## What probing established (Blender 5.3.0, Starfire, GUI, `--factory-startup`)

Probe scripts: `docs/research/live-collab/probe_timer_undo.py` and `probe_look.py`.
Each step runs in its own timer tick, as Brokkr's drain does.

1. **A write from a timer with no undo push is not a step, and it survives undo.** The
   cube moved to x=1 with no push; one `ed.undo` left it at x=1. The next push captured
   it, so the agent's write became part of the next step, whoever made it (case A). The
   vendor warning (`.undo-timer-warning`) is real for unpushed writes, and the failure is
   worse than "not undoable": the edit is misattributed.
2. **An explicit `ed.undo_push` from a timer makes a correct step.** x=2 pushed, x=3
   pushed; undo gave 2, undo gave 1 (the earlier step), redo gave 2 (case B).
3. **An UNDO-flagged operator called from a timer pushes its own step.** A sphere added
   by `primitive_uv_sphere_add` vanished on one undo with no explicit push (case C). An
   action that calls two operators therefore makes two steps unless told otherwise.
4. **Operators called with `undo=False` push nothing; one explicit push then covers
   them.** Cube and cone added with `("EXEC_DEFAULT", False)`, one push, one undo removed
   both, a second undo changed nothing (case E). This is the mechanism for "one intent,
   one step".
5. **Edit Mode:** a bmesh write plus push in Edit Mode is reverted by one undo, and that
   undo also left Edit Mode (the agent had entered it in the same probe); the mesh kept
   its original vertex (case D). Mode entry and the agent step are not cleanly separable
   when the agent itself changed mode. Not yet probed: the human in Edit Mode and the
   agent writing.
6. **Driving `ed.undo`/`ed.redo` programmatically from timers crashed Blender 2 of 2
   times** in the long sequence (A through E in one session), with
   `EXCEPTION_ACCESS_VIOLATION` in UI draw code after a memfile undo
   (`outliner_draw_restrictbuts`, then `psys_get_current` from the properties editor). The
   short sequences (C alone, D alone, E alone) did not crash. Cause not isolated; the
   probe's own `temp_override` with a captured region is a suspect.
7. **The agent can see what the human sees.** `bpy.ops.screen.screenshot_area` on the
   3D view from a timer: 7 of 7 `FINISHED`, median 72.5 ms over runs 2-7 at 1574x888,
   about 609 KB PNG, and it captured the splash screen over the viewport, so it is the
   human's view, overlays and popups included. Each capture stalls her UI for that long.
8. **Edit Mode selection reads live** through `bmesh.from_edit_mesh` without leaving Edit
   Mode: selected vertices `[0, 3]`, 0.013 ms, mode still `EDIT_MESH`.

Not yet probed, and owed before the cut that depends on it: whether depsgraph updates
caused by an agent intent arrive inside the timer callback or after it returns (this
decides how human edits are told from agent edits); and whether a human Ctrl+Z inside a
pending agent intent's base window can be detected reliably by `undo_post`.

## Design truths

**One agent turn primitive.** Every agent mutation in Blender goes through one function
in the add-on: admit (sink enabled, `requestedBy` present, id unused, base fresh), run
the action with every operator called `undo=False`, push exactly one undo step labelled
`Brokkr <requestedBy>: <action> <commandId[:8]>`, write the receipt. A refusal or a
failure pushes nothing and leaves the scene as it was. Typed actions, the node actions,
and `run` if Q1 keeps it, all use it; there is no second writer.

**Undo belongs to the human.** Blender's one linear stack is the shared history. The
agent's steps sit in it, labelled, between hers; she undoes them with Ctrl+Z like her
own. The agent never calls `ed.undo` or `ed.redo` (probe 6); an agent that wants to back
out sends a new compensating intent, which is one more step. Undoing an agent step that
sits under later human steps is not offered: Blender's stack is linear and per-user undo
is out of scope.

**Stop is one control, and only the human holds it.** The Brokkr panel's Stop turns the
command sink off and gives every pending intent a `stopped` receipt without running it.
An action already running finishes (a blocking native call cannot be interrupted, as in
blender-copilot); it is one undo step, so Stop plus Ctrl+Z always returns her scene. No
intent can turn the sink on. Re-enabling is a fresh decision, and intents queued before
Stop never run.

**The agent sees her view and her edits.** `look` is a read intent: it captures her 3D
view to a scratch PNG named by command id (ruling `brush-tree:ruling:look-files-are-scratch`)
and returns the path; it pushes no undo step. The snapshot gains the Edit Mode selection
and a Blender session id plus human-edit sequence numbers: one counter for the session,
the last sequence at which the human touched each object, and the last sequence at which
she undid or redid. The agent reads "what changed since I last looked" from those.

**A human edit is never silently overwritten.** Every mutating intent names the base
sequence it was planned against. If the human touched any datablock the intent targets
since that base, or undid or redid since it, or the session id changed, the intent is
refused with a `conflict` receipt naming what changed, and nothing is applied. The
agent looks again and re-plans. Granularity is fork Q3.

**Presence is derived.** The panel shows which agents have intents or receipts in the
last minutes, the running or last intent with its one-line `note`, and the recent
receipts with their undo labels. It reads the intent and receipt documents; it owns no
state of its own.

**Hands are a CLI.** `brokkr-ctl blender` (Rust, ruling `brush-tree:ruling:fitting-home-ruled`)
writes intents and reads receipts and snapshots through the Blender mirror store
(`brush-tree:ruling:blender-transport-ruled`), prints plain text or paths, and its
`--help` is the schema (`brush-tree:ruling:cli-not-mcp`, `:help-is-the-schema`). It owns
no state, policy or ledger (brush-tree target invariant `brokkr-authority-holds`).

## Authority map

- **Owner.** The add-on's agent turn primitive owns whether and how an agent intent
  changes the live scene. Blender owns scene truth and the undo stack. The human owns
  the sink toggle, Stop, and undo.
- **Inputs.** Intent documents; the snapshot's human-edit sequences; the sink toggle.
- **Outputs.** One undo step per accepted mutating intent; one receipt per intent;
  the refreshed snapshot; look PNG paths.
- **Derived state.** Presence (from intents and receipts). Human-edit sequences
  (from depsgraph and undo handlers, observations only). Look PNGs (telemetry).
- **Forbidden writers.** `execute_command` called outside the primitive; operators
  called with undo on inside an agent action; any raw RNA write by an agent without the
  closing push; `ed.undo`/`ed.redo` from add-on code; the debug-mirror JSON import
  (`blender_target.py` `_import_debug_command_files`) as a second door for intents;
  `brokkr-ctl` opening the store to decide anything.
- **Shared paths.** brokkr-ctl intents, panel buttons that act on the scene, sync-organ
  intents from `brokkr-daemon sync-once`, and replayed intents use the one primitive.
- **Deletion line.** The debug-mirror intent import goes before the primitive lands;
  `drain_commands` stops calling `execute_command` directly.

## Identity, lifecycle and authority

| Persistent kind | What names it | What happens to it over time | Who decides |
|---|---|---|---|
| Blender command intent `brokkr.blender.command_intent.v0` (gains `requestedBy`, `baseSeq`, `note`) | `blender/commands/{commandId}`; ids single-use, minted by the writer (Unity F6 A, `brush-tree:ruling:blender-sink-mirrors-unity`) | Written once by a caller. Executed at most once or refused. Removed when its receipt is written, as today. Never rewritten. | Callers write. The agent turn primitive alone decides admission and execution. |
| Blender command receipt `brokkr.blender.command_receipt.v0` (gains `requestedBy`, `outcome` in accepted, denied, conflict, stopped, failed, `undoLabel`, `lookPath`, and for `run` the script text and SHA-256) | `blender/receipts/{commandId}`, one per intent | Written once, after the primitive decides. Pruned by count with Unity's cap and prune rule. The only proof an intent ran. | The primitive alone. Callers and the panel read. |
| Agent identity `requestedBy` | `<mind>/<agent>` stated by the caller (brokkr-ctl takes it from `EUREKA_INSTANCE` and a flag) | Carried on each intent into its receipt and undo label; not stored on its own. | The caller states it; the primitive refuses an intent without it. The session token proves admission, not identity. |
| Agent undo step | Blender undo stack entry labelled `Brokkr <requestedBy>: <action> <commandId[:8]>` | Pushed once per accepted mutating intent; lives as Blender's stack does (step limit, file load); never persisted by Brokkr. | Blender owns the stack. The primitive pushes. Only the human undoes or redoes. |
| Blender session id | uuid minted at add-on register and on each `load_post` | Replaced when Blender restarts or a file loads; every older base is then stale. | The add-on alone. |
| Human-edit sequences (snapshot fields: `humanEditSeq`, per-object `lastHumanEditSeq`, `lastUndoSeq`) | Integers within a session id | Monotonic within a session; reset with it. Observations, never scene truth. | The add-on's depsgraph and undo handlers alone. |
| Host snapshot `brokkr.blender.host_snapshot.v0` (gains Edit Mode selection, session id, the sequences above, sink state) | `blender/host/current`, overwritten | Refreshed on depsgraph update and after each intent. | The add-on alone. |
| Command sink toggle (the existing `auto_drain_commands` preference) | Add-on preference, echoed in the snapshot | Off by default. Stop turns it off; only the human turns it on. | The human only. No intent writes it. |
| Script toggle (only if Q1 = b) | A second add-on preference, echoed in the snapshot | Off by default, independent of the sink. | The human only. |
| Look PNG | `<scratch>/look/{commandId}.png` | Pruned by count; never read back as truth. | The primitive writes; `brush-tree:ruling:look-files-are-scratch` governs. |

## Not in scope

Human-to-human replication or several Blender instances in one session (Multi-User's
domain). Agents on another host reaching the operator's Blender: the transport is not
widened beyond what the add-on serves today. Per-user or selective undo. An approval gate
before each agent action (unless Q2 rules otherwise). A 3D-view overlay of the agent's
presence; the panel carries presence in this revision. The Unity surface and
`brokkr-command`. The brush-tree vocabulary, Geometry.Csg and OpenSCAD text (brush-tree
owns them). Agent-initiated save and quit (`brush-tree:ruling:run-admitted-when-enabled`
keeps them off the allowed list). Asset libraries and generators. An MCP server.

## Open forks (draft questions; Self admits)

- **Q1. Free-form Python.** Today the Blender add-on has no script action. Libby's
  Defaulted ruling `brush-tree:ruling:run-admitted-when-enabled` would add `run`, admitted
  whenever agent commands are on. Options: (a) typed actions only; (b) `run` behind its
  own off-by-default toggle, one undo step, script text in the receipt; (c) the Defaulted
  ruling as written. Recommend (b).
- **Q2. Act then undo, or approve first.** Recommend act then undo, with Stop.
- **Q3. Conflict granularity.** (a) any human edit since the base refuses; (b) only edits to
  the intent's targets, plus any undo or redo. Recommend (b), after the depsgraph
  attribution probe.
- **Q4. Who builds `brokkr-ctl blender`.** Recommend this campaign builds the session
  subcommands in Rust per Libby's rulings, and brush-tree adds its tree commands to the
  same binary later.
