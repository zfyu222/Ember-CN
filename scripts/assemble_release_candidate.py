"""Assemble the local release-preparation tree; public release is gated separately."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
from zipfile import ZIP_DEFLATED, ZipFile

TITLE = '[子非鱼Ai汉化]《余烬》/《Ember》'


def archive_name(version):
    if not re.fullmatch(r'[1-9]\d*\.\d+', version):
        raise ValueError('Invalid release version')
    return f'Ember_子非鱼汉化{version}.zip'


def changelog(config, previous):
    version = config['version']
    if version == '1.0' and previous is None:
        return 'v1.0：首次发布'
    if previous is None or not config.get('changes'):
        raise ValueError('An upgrade requires the previous ZIP and release changes')
    with ZipFile(previous) as archive:
        guide = archive.read('补丁说明.txt').decode('utf-8-sig')
    _, heading, history = guide.replace('\r\n', '\n').rpartition('\n更新日志\n')
    if not heading or not history.strip() or f'v{version}：' in history:
        raise ValueError('Previous release changelog is missing or already contains this version')
    return f"{history.rstrip()}\nv{version}：{config['changes']}"


def describe(config, previous):
    return '\n\n'.join((
        TITLE,
        'Steam商店: https://store.steampowered.com/app/339580/Ember/',
        f"下载地址:{config.get('download_url', config['github'] + '/releases/')}\n"
        f"或者网盘链接: {config['mirror_name']} {config['mirror_url']}\n"
        '请订阅github地址或者网盘地址，以便在补丁更新时获得通知',
        '游戏介绍\n你将扮演复活的光明使者，带领同伴从地下古冢出发，穿过森林、荒漠和地牢。'
        '在分支任务中选择立场，搜集材料制作装备，并在可暂停的实时战斗中指挥队伍、搭配技能。',
        '安装汉化\n解压到 Ember.exe 所在文件夹，双击“安装汉化.cmd”。',
        '补丁升级\n覆盖解压新版补丁后，双击“安装汉化.cmd”。',
        '卸载汉化\n双击“卸载汉化.cmd”。',
        '适用版本\nSteam Windows 版 1.046（Build 2430629）。',
        '汉化内容\n简体中文界面、对白、任务、物品、书籍及部分场景和界面贴图。',
        '说明\n本补丁使用 AI 辅助翻译，请适当降低预期。',
        '更新日志\n' + changelog(config, previous),
    )) + '\n'


def file_record(path, relative):
    with path.open('rb') as stream:
        return {'path':relative, 'size':path.stat().st_size,
                'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}


def assemble(prep, output, installer, previous):
    delta = json.loads((prep/'Delta/delta.json').read_text('utf-8'))
    config = json.loads((prep/'release-config.json').read_text('utf-8'))
    version = config['version']
    release_name = archive_name(version)
    guide = describe(config, previous)
    payload = output/'汉化文件'
    payload.mkdir(parents=True)
    for name in ('delta.json','payload.bin'):
        shutil.copy2(prep/'Delta'/name,payload/name)
    helper = output/'汉化工具'
    helper.mkdir()
    shutil.copy2(installer,helper/'patch.ps1')
    for label, action in (('安装','Install'),('卸载','Uninstall')):
        body = ('@echo off\nchcp 65001 >nul\n'
                'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0汉化工具\\patch.ps1" -Action '
                + action + '\nset "patch_status=%errorlevel%"\npause\nexit /b %patch_status%\n')
        (output/f'{label}汉化.cmd').write_text(body,'utf-8',newline='\r\n')
    shutil.copytree(prep/'Licenses',output/'字体许可')
    (output/'补丁说明.txt').write_text(guide,'utf-8-sig')
    manifest = {
        'archive': release_name,
        'version': version,
        'install_mode':'ember-delta',
        'targets':[dict(path=r['path'],sha256=r['sha256'],size=r['size'],
                        archive_path='汉化文件/payload.bin') for r in delta['files']],
        'files':[file_record(path,path.relative_to(output).as_posix())
                 for path in sorted(output.rglob('*')) if path.is_file()],
    }
    (output/'PATCH_MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n','utf-8')
    files = [*manifest['files'],file_record(output/'PATCH_MANIFEST.json','PATCH_MANIFEST.json')]
    (output/'SHA256SUMS.txt').write_text(''.join(f"{r['sha256']}  {r['path']}\n" for r in files),'utf-8')
    print(f"{len(manifest['targets'])} targets; {len(files)} package files")


def release_zip(project, staged):
    sys.path.insert(0, str(project.parents[1] / 'Tools/localization'))
    from translation_workflow import Workflow

    manifest = json.loads((staged/'PATCH_MANIFEST.json').read_text('utf-8'))
    approved = Workflow(project).release_check()
    targets = {(r['path'], r['sha256']) for r in manifest['targets']}
    tested = {(r['game_path'], r['sha256']) for r in approved['payload_files']}
    if targets != tested:
        raise ValueError('当前发布候选与发布检查记录的载荷不一致。')
    names = set()
    for row in manifest['files']:
        relative = Path(row['path'])
        if relative.is_absolute() or '..' in relative.parts or relative.as_posix() in names:
            raise ValueError('无效或重复的包内路径。')
        actual = file_record(staged/relative, row['path'])
        if actual != row:
            raise ValueError(f'发布文件已变化：{relative}')
        names.add(relative.as_posix())
    names |= {'PATCH_MANIFEST.json','SHA256SUMS.txt'}
    if names != {p.relative_to(staged).as_posix() for p in staged.rglob('*') if p.is_file()}:
        raise ValueError('发布目录内容与清单不符。')
    delta = json.loads((staged/'汉化文件/delta.json').read_text('utf-8'))
    if {(r['path'], r['sha256']) for r in delta['files']} != targets:
        raise ValueError('差分重建目标与发布清单不一致。')
    checks = [*manifest['files'], file_record(staged/'PATCH_MANIFEST.json','PATCH_MANIFEST.json')]
    expected = ''.join(f"{r['sha256']}  {r['path']}\n" for r in checks)
    if (staged/'SHA256SUMS.txt').read_text('utf-8') != expected:
        raise ValueError('SHA256SUMS.txt 与清单不一致。')
    name = archive_name(manifest.get('version', '1.0'))
    if manifest['archive'] != name:
        raise ValueError('Unexpected release archive name')
    output = project/'Dispatch'/name
    with ZipFile(output, 'x', ZIP_DEFLATED) as archive:
        for name in sorted(names):
            archive.write(staged/name, name)
    with ZipFile(output) as archive:
        if set(archive.namelist()) != names or archive.testzip():
            raise ValueError('ZIP 校验未通过。')
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--previous',type=Path,help='Read the changelog from the previous published ZIP')
    parser.add_argument('--release-project',type=Path, help='仅在当前载荷通过发布检查后生成正式 ZIP')
    parser.add_argument('--staged',type=Path)
    args = parser.parse_args()
    if args.release_project:
        if not args.staged or args.preparation or args.output or args.previous:
            parser.error('--release-project requires --staged')
        release_zip(args.release_project.resolve(),args.staged.resolve())
    else:
        if not args.preparation or not args.output or args.staged:
            parser.error('preparation requires --preparation and --output')
        if args.output.exists():
            raise FileExistsError(args.output)
        assemble(args.preparation,args.output,Path(__file__).with_name('player_delta_installer.ps1'),args.previous)
