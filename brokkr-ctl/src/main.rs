//! brokkr-ctl: command-line hands for Brokkr's creative-tool surfaces.

mod actions;
mod blender;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let code = match args.split_first() {
        Some((group, rest)) if group == "blender" => blender::run(rest),
        Some((flag, _)) if matches!(flag.as_str(), "--help" | "-h" | "help") => {
            print!(
                "brokkr-ctl <group> ...\n\ngroups:\n  blender   send intents to the live Blender add-on (`brokkr-ctl blender --help`)\n"
            );
            Ok(0)
        }
        _ => Err(anyhow::anyhow!("usage: brokkr-ctl blender <send|wait|receipts|status> ...")),
    };
    match code {
        Ok(code) => std::process::exit(code),
        Err(error) => {
            eprintln!("error: {error:#}");
            std::process::exit(1);
        }
    }
}
