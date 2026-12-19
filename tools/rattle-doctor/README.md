# Rattle doctor

Check your machine before starting a multi-hour compiler build. From the
repository root, run the following with Python 3.9 or later.

```sh
python3 -I -B tools/rattle-doctor/doctor.py
python3 -I -B tools/rattle-doctor/doctor.py --editor --json
```

Both commands report two independent profiles. The default exit status checks
the native source bootstrap. Use `--editor` to check just Python and the files
for [source navigation](../rattle-lsp/server.py) and [diagnostic display](../rattle-display/README.md).
Use `--json` for machine-readable output. An empty `bootstrap_issues` or
`editor_issues` array means the corresponding local probes passed.

| Exit | Meaning |
| --- | --- |
| 0 | Local checks passed for the selected profile. Review the manual checks before building. |
| 1 | A requirement is missing, below the recommended budget or could not be detected. |
| 2 | Invalid command arguments. |

On a Mac or ARM machine, use the editor tools locally. For example, from a
trusted checkout, print the declarations from a Rattle source file.

```sh
python3 tools/rattle-lsp/server.py --outline rattle/compiler/cli/src/render.rt
```

For a native bootstrap, use x86-64 Linux with AVX2 exposed to the guest if
using a VM. Run the doctor there. Review the [build instructions](../../rattle/README.md#building-from-source)
before using the reported commands. The doctor follows the 32 GiB source
build guidance and uses the getting-started estimate of 10 GB free as a
screening threshold. The 12-core figure is a timing reference. Budget 100 GB
for the full tests, which the project recommends running in a sandbox.

The doctor only inspects host information, disk usage, executable availability
and selected checkout paths. It never runs the toolchain, starts a build or
contacts the network. The commands above isolate Python from local imports and
disable bytecode writes. Check network access, Bash and coreutils versions,
the Rust target and Bazelisk manually. Bazelisk is for the examples and tests.
Reported RAM includes common Linux cgroup limits where visible. Nested limits,
filesystem quotas and actual available memory can differ.

Run the checks for the doctor itself with
`python3 -B tools/rattle-doctor/test_doctor.py -v`.
