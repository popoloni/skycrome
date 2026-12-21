"""Generate a plain, self-contained script for Pythonista, without a runtime loader.

Only top-level imports of the form 'from cielo.x import y' are linked.
Each symbol must have one definition. Fail early for cycles, collisions or
unsupported import forms rather than emitting a subtly different program.
"""
import argparse
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = '''# coding: utf-8
"""Skycrome • Pythonista 3

Apri questo file e premi ▶. Scegli File o Foto. La prima voce con la stella
propone un profilo. I 199 campi del catalogo sono disponibili offline.
La verifica online è facoltativa e richiede conferma. Per mantenere il
prodotto a 16 bit scegli Salva in File.

Questo file è generato da tools/build.py. Modifica i sorgenti in cielo/
e ricrea il file per mantenere coerenti le due distribuzioni.
"""
'''


def assemble(root=ROOT):
    sections = [HEADER]
    owners, active, done = {}, set(), set()
    imports = {}

    def visit(module):
        if module in done:
            return
        if module in active:
            raise ValueError(f'Cyclic import at {module}')
        active.add(module)
        path = root.joinpath(*module.split('.')).with_suffix('.py')
        source = path.read_text(encoding='utf-8')
        tree = ast.parse(source, filename=str(path))
        lines = source.splitlines(keepends=True)
        for node in tree.body:
            if isinstance(node, ast.ImportFrom) and (node.level or (node.module or '').startswith('cielo.')):
                if node.level or any(a.asname or a.name=='*' for a in node.names):
                    raise ValueError(f'Unsupported import in {module} line {node.lineno}')
                visit(node.module)
                for a in node.names:
                    if a.name not in owners:
                        raise ValueError(f'Unknown name {node.module}.{a.name}')
                for i in range(node.lineno-1, node.end_lineno):
                    lines[i] = ''
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    binding = a.asname or a.name.split('.')[0]
                    target = (getattr(node, 'module', None), a.name.split('.')[0])
                    if binding in owners or imports.setdefault(binding, target)!=target:
                        raise ValueError(f'Conflicting import {binding} in {module}')
            else:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    names = [node.name]
                elif isinstance(node, ast.Assign):
                    names = [n.id for n in node.targets]
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
                    names = []
                else:
                    raise ValueError(f'Unsupported top level statement in {module} line {node.lineno}')
                for name in names:
                    if name in owners or name in imports:
                        raise ValueError(f'Duplicate symbol {name} in {module}')
                    owners[name] = module
        sections.append(f'# ===== {module} =====\n' + ''.join(lines).strip() + '\n')
        active.remove(module)
        done.add(module)

    visit('cielo.ui.pythonista')
    sections.append("__all__.append('run_ios')\n")
    sections.append("if __name__ == '__main__':\n    run_ios()\n")
    result = '\n\n'.join(sections)
    for node in ast.walk(ast.parse(result)):
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            names = [node.module or ''] if isinstance(node, ast.ImportFrom) else [n.name for n in node.names]
            if any(name.split('.')[0]=='cielo' for name in names):
                raise ValueError('Unlinked project import')
    compile(result, '<Pythonista>', 'exec')
    return result.encode('utf-8')


def artifact():
    tree = ast.parse((ROOT/'cielo/version.py').read_text(encoding='utf-8'))
    version = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign))
    return ROOT / ('Skycrome_v' + version.replace('.', '_') + '.py')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Fail if the release differs from current sources')
    args = parser.parse_args()
    output, data = artifact(), assemble()
    if args.check:
        if not output.is_file() or data != output.read_bytes():
            raise SystemExit('Ricostruire il file con python tools/build.py')
    else:
        output.write_bytes(data)
    print(output.name, len(data), 'byte')


if __name__ == '__main__':
    main()
