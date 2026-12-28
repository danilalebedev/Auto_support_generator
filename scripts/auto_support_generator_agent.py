from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--si-generator-chemdraw-names"]:
        from si_generator.chemdraw_names import main as names_main

        return names_main(args[1:])
    if args[:1] == ["--json"]:
        from si_generator.agent_cli import main as json_main

        return json_main(args[1:])
    from si_generator.agent_mcp import main as mcp_main

    return mcp_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
