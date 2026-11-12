"""Verify the reverse-engineering toolkit installed in this venv."""
from __future__ import annotations

import importlib

PACKAGES = ("capstone", "pefile", "olefile", "construct", "lief", "frida", "win32api", "win32clipboard")
SAMPLE = bytes.fromhex("55 48 89 e5 48 83 ec 10 c7 45 fc 00 00 00 00")


def main() -> int:
    for name in PACKAGES:
        module = importlib.import_module(name)
        print(f"ok  {name:<14} {getattr(module, '__version__', '')}")

    from capstone import CS_ARCH_X86, CS_MODE_64, Cs

    instructions = list(Cs(CS_ARCH_X86, CS_MODE_64).disasm(SAMPLE, 0x1000))
    assert instructions and instructions[0].mnemonic == "push", instructions
    assert instructions[0].op_str == "rbp", instructions[0].op_str
    print(f"ok  capstone disasm: {instructions[0].mnemonic} {instructions[0].op_str}, {len(instructions)} insns")

    import pefile

    assert hasattr(pefile, "PE")
    import olefile

    assert hasattr(olefile, "OleFileIO")
    print("all reverse-engineering tools ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())