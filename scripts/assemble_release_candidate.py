"""Assemble the local release-preparation tree; public release is gated separately."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

TITLE = '[子非鱼Ai汉化]《余烬》/《Ember》'


def describe(config):
    return '\n\n'.join((
        TITLE,
        'Steam商店: https://store.steampowered.com/app/339580/Ember/',
        f"下载地址:{config['github']}/releases/\n"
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
        '更新日志\nv1.0：首次发布',
    )) + '\n'


def file_record(path, relative):
    with path.open('rb') as stream:
        return {'path':relative, 'size':path.stat().st_size,
                'sha256':hashlib.file_digest(stream,'sha256').hexdigest()}


def assemble(prep, output, installer):
    delta = json.loads((prep/'Delta/delta.json').read_text('utf-8'))
    config = json.loads((prep/'release-config.json').read_text('utf-8'))
    payload = output/'汉化文件'
    payload.mkdir(parents=True)
    for name in ('delta.json','payload.bin'):
        shutil.copy2(prep/'Delta'/name,payload/name)
    helper = output/'汉化工具'
    helper.mkdir()
    shutil.copy2(installer,helper/'patch.ps1')
    for label, action in (('安装','Install'),('卸载','Uninstall')):
        body = '@echo off\nchcp 65001 >nul\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0汉化工具\\patch.ps1" -Action ' + action + '\npause\n'
        (output/f'{label}汉化.cmd').write_text(body,'utf-8',newline='\r\n')
    shutil.copytree(prep/'Licenses',output/'字体许可')
    (output/'补丁说明.txt').write_text(describe(config),'utf-8-sig')
    manifest = {
        'archive': 'Ember_子非鱼汉化1.0.zip',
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preparation',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    assemble(args.preparation,args.output,Path(__file__).with_name('player_delta_installer.ps1'))
