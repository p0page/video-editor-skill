"""Small stdio client for hosts without a registered SpliceKit MCP."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

SERVER = Path(os.environ.get('SPLICEKIT_MCP',
              '/Applications/SpliceKit.app/Contents/Resources/mcp/splicekit-mcp'))


def invoke(name, args):
    if name == 'generate_fcpxml':
        # SpliceKit silently uses 24 fps for unrecognized rate labels.
        if any(type(args.get(k)) is not int or args[k] <= 0 for k in ('width', 'height')):
            raise ValueError('Specify positive integer width and height for the new project')
        if args.get('frame_rate') not in ('23.976','24','25','29.97','30','48','50','59.94','60'):
            raise ValueError('Specify a supported frame_rate string or use custom FCPXML')
    with subprocess.Popen([str(SERVER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding='utf8') as proc:
        def rpc(method, params, number=None):
            msg = dict(jsonrpc='2.0', method=method, params=params)
            if number is not None:
                msg['id'] = number
            print(json.dumps(msg), file=proc.stdin, flush=True)
            if number is None:
                return
            for line in proc.stdout:
                reply = json.loads(line)
                if reply.get('id') != number:
                    continue
                if 'error' in reply:
                    raise ValueError(reply['error'])
                return reply['result']
            raise ValueError('SpliceKit closed the connection')
        try:
            rpc('initialize', dict(protocolVersion='2025-06-18', capabilities={},
                                   clientInfo=dict(name='video-editor', version='1')), 1)
            rpc('notifications/initialized', {})
            if name == 'tools':
                return rpc('tools/list', {}, 2)['tools']
            result = rpc('tools/call', dict(name=name, arguments=args), 2)
            if result.get('isError'):
                raise ValueError(result.get('content'))
            raw = result.get('structuredContent', {}).get('result')
            if isinstance(raw, str):
                try:
                    return json.loads(raw)
                except json.JSONDecodeError:
                    return raw
            return result
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('tool', help='status, tools, snapshot or a native MCP tool name')
    cli.add_argument('--out', type=Path, help='New absolute .fcpxml path for snapshot')
    cli.add_argument('--stdin', action='store_true', help='Read native arguments as a JSON object')
    args = cli.parse_args()
    payload = json.load(sys.stdin) if args.stdin else {}
    if not isinstance(payload, dict):
        cli.error('Expected a JSON object')
    if args.tool == 'snapshot':
        path = args.out
        if not path or not path.is_absolute() or path.suffix != '.fcpxml' or path.exists() or path.is_symlink():
            cli.error('Specify an unused absolute .fcpxml path')
    elif args.out:
        cli.error('--out is for snapshot only')

    def timeout(*_):
        raise TimeoutError('MCP timed out. Reread the project before retrying any change.')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(60)
    if args.tool == 'status':
        result = invoke('bridge_status', {})
        if not isinstance(result, dict) or not result.get('fcp_version'):
            raise ValueError('No active FCP bridge: '+str(result)[:250])
        return {k:result.get(k) for k in ('pid','fcp_version','splicekit_version')}
    if args.tool == 'snapshot':
        result = invoke('export_xml', dict(path=str(path)))
        if not path.is_file() or not path.stat().st_size:
            raise ValueError('No project export: '+str(result)[:300])
        return dict(snapshot=str(path))
    return invoke(args.tool, payload)


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except (OSError, ValueError, KeyError) as error:
        sys.exit('SpliceKit: '+str(error))
