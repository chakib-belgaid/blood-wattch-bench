"""Fixed compiler inputs. A model supplies none of these switches or paths."""

CRATES = "core,os,access,heap,global,alloc,std"


def build_command(source, output, *, worker=False):
    return [
        "/opt/rattle/rattle",
        "build",
        "--unproved",
        *(["-O3", "--whole-program"] if worker else []),
        "--threads",
        "1",
        "--crate-name",
        "submission",
        "--output",
        str(output),
        "--library-crates",
        CRATES,
        *(f"{name}=/opt/rattle/{name}.rti" for name in CRATES.split(",")),
        f"submission={source},core,std",
    ]
