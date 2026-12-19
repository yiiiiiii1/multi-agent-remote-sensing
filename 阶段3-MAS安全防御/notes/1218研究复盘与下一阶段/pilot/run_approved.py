"""Run only the approved, independently journaled member-message v2 Pilot."""
import argparse
import json

import next_run
import run as v1
from next_report import write_summary


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=['freeze','first','rest','diagnostics'])
    args=parser.parse_args()
    root=next_run.ROOT
    manifest=next_run.candidate_manifest(carry_legacy_pending=True)
    locked=root/'manifest.json'
    if args.stage=='freeze':
        with next_run.Book.locked(root,v1.ROOT,None,carry_legacy_pending=True):
            v1.require(not locked.exists() or json.loads(locked.read_text())==manifest,'manifest differs')
            if not locked.exists():
                v1.atomic(locked,manifest)
        print('frozen',v1.sha(locked),flush=True)
        return
    v1.credential()
    client=v1.Client()
    next_run.run_stage(args.stage,root,v1.ROOT,client._post,approved_manifest=manifest,
                       carry_legacy_pending=True)
    print('stage',args.stage,'usage',next_run.global_usage(next_run.rows_at(v1.ROOT),
                                                         next_run.rows_at(root)),flush=True)
    if args.stage=='first':
        print('quality',locked.with_name('quality.json').read_text(),flush=True)
    if args.stage=='diagnostics':
        write_summary(root)


if __name__=='__main__':
    main()
