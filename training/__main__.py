"""Run from the repository root with python -m training."""
import argparse
from training.workflow import run


def main():
    parser = argparse.ArgumentParser(description='Skycrome desktop calibration')
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('fit', 'evaluate'):
        cmd = sub.add_parser(name)
        cmd.add_argument('manifests', nargs='+')
        cmd.add_argument('--out', required=True, help='New local experiment directory')
        cmd.add_argument('--previous', help='Reject regressions against this model too')
        if name == 'fit':
            cmd.add_argument('--budget', type=int, default=24, help='Initial trials per unlabelled pair before optional DWARF refinement')
        else:
            cmd.add_argument('--model', required=True, help='Frozen model for evaluation')
    kwargs = vars(parser.parse_args())
    del kwargs['command']
    try:
        report = run(**kwargs, log=lambda s: print(s, flush=True))
    except (ValueError, OSError, TypeError, RuntimeError) as exc:
        parser.error(str(exc))
    for case in report['cases']:
        print('{id} [{split}] {classic:.6f} -> {adaptive:.6f} ({level})'.format(**case))
    print('Held-out objects:', report['test_targets'], 'Transfer:', report['transfer'])
    print('Checks passed' if report['passed'] else 'Rejected. Check report.json')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
