import argparse
import json
import sqlite3
import sys

from .console import Station, serve
from .evidence import sheet_summary
from .exercises import bench, demo, fuzz, inspect_replay, rehearse
from .witness import read_document

DOCUMENT = ('diagnose','plan','queue','read-scan','preview','scan-sheet','zero-review','dispatch','amend')
BY_SURVEY = ('quality','gains','scatter','review-signals','usage')
BY_SESSION = ('close','session','audit-session','handoff','groups','laboratory','scan-envelopes')
BY_JOB = ('receipt','scan-audit')
DUOS = {'drift':('before','after'),'handoff-compare':('before','after'),'compare-scans':('before','after'),
        'agreement':('survey','group'),'head':('survey','head'),'witness':('survey','tile'),'out':('job','scan')}


def options():
    parser=argparse.ArgumentParser(prog='crosslight',description='Inspect optical-head observations and operate the departure gate')
    parser.add_argument('--archive',default='line.sqlite3')
    sub=parser.add_subparsers(dest='command',required=True)
    for command in DOCUMENT:
        sub.add_parser(command).add_argument('file')
    for commands,key in ((BY_SURVEY,'survey'),(BY_SESSION,'session'),(BY_JOB,'job')):
        for command in commands:
            sub.add_parser(command).add_argument(key)
    for command,keys in DUOS.items():
        task=sub.add_parser(command)
        for key in keys:
            task.add_argument(key)
    for name in ('status','demo','rehearse','inspect-replay','verify','calibrations'):
        sub.add_parser(name)
    task=sub.add_parser('head-delta')
    for key in ('survey','first','second'):
        task.add_argument(key)
    export=sub.add_parser('export')
    export.add_argument('session')
    export.add_argument('--file')
    sub.add_parser('copy').add_argument('file')
    speed=sub.add_parser('bench')
    speed.add_argument('--seed',type=int,default=41)
    speed.add_argument('--blocks',type=int,default=80)
    replay=sub.add_parser('fuzz')
    replay.add_argument('--seed',type=int,default=41)
    replay.add_argument('--trials',type=int,default=20)
    service=sub.add_parser('serve')
    service.add_argument('--host',default='127.0.0.1')
    service.add_argument('--port',type=int,default=8080)
    return parser


def execute(station,args):
    command=args.command
    if command in DOCUMENT:
        body=read_document(args.file)
        if command == 'scan-sheet':
            return sheet_summary(body)
        return getattr(station,command.replace('-','_'))(body)
    if command in DUOS:
        return getattr(station,command.replace('-','_'))(*(getattr(args,key) for key in DUOS[command]))
    for commands,key in ((BY_SURVEY,'survey'),(BY_SESSION,'session'),(BY_JOB,'job')):
        if command in commands:
            return getattr(station,command.replace('-','_'))(getattr(args,key))
    if command == 'bench':
        return bench(args.seed,args.blocks)
    if command == 'fuzz':
        return fuzz(args.seed,args.trials)
    if command == 'demo':
        return demo(args.archive)
    if command == "inspect-replay":
        return inspect_replay(args.archive)
    if command == 'rehearse':
        return rehearse(args.archive)
    if command == 'export':
        return station.export(args.session,args.file)
    if command == 'copy':
        return station.copy(args.file)
    if command == 'head-delta':
        return station.head_delta(args.survey,args.first,args.second)
    return getattr(station,command.replace('-','_'))()


def main(argv=None):
    args=options().parse_args(argv)
    try:
        if args.command == 'serve':
            serve(args.host,args.port,args.archive)
            return 0
        result=execute(Station(args.archive),args)
    except (OSError,ValueError,sqlite3.Error) as error:
        print(json.dumps({'error':str(error)}),file=sys.stderr)
        return 2
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
