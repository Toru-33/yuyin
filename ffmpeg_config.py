# -*- coding: utf-8 -*-
"""
FFmpeg 路径配置模块
用于指定项目使用的FFmpeg可执行文件路径
"""

import os

# 获取项目根目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

# FFmpeg 可执行文件路径配置
# 优先使用项目目录下的完整版FFmpeg（包含libass）
FFMPEG_DIR = os.path.join(PROJECT_ROOT, "ffmpeg", "bin")
FFMPEG_PATH = os.path.join(FFMPEG_DIR, "ffmpeg.exe")
FFPROBE_PATH = os.path.join(FFMPEG_DIR, "ffprobe.exe")

def get_ffmpeg_path():
    """获取FFmpeg可执行文件路径"""
    if os.path.exists(FFMPEG_PATH):
        return FFMPEG_PATH
    else:
        # 如果项目目录下没有，使用系统PATH中的ffmpeg
        return "ffmpeg"

def get_ffprobe_path():
    """获取FFprobe可执行文件路径"""
    if os.path.exists(FFPROBE_PATH):
        return FFPROBE_PATH
    else:
        return "ffprobe"

def check_ffmpeg():
    """检查FFmpeg是否可用并返回版本信息"""
    import subprocess
    
    ffmpeg = get_ffmpeg_path()
    try:
        result = subprocess.run([ffmpeg, '-version'], capture_output=True, text=True)
        if result.returncode == 0:
            version_line = result.stdout.split('\n')[0]
            has_libass = '--enable-libass' in result.stdout
            return {
                'available': True,
                'path': ffmpeg,
                'version': version_line,
                'has_libass': has_libass
            }
    except Exception as e:
        pass
    
    return {
        'available': False,
        'path': ffmpeg,
        'version': None,
        'has_libass': False
    }

if __name__ == "__main__":
    # 测试FFmpeg配置
    print("FFmpeg 路径配置")
    print("="*50)
    print(f"项目目录: {PROJECT_ROOT}")
    print(f"FFmpeg目录: {FFMPEG_DIR}")
    print(f"FFmpeg路径: {FFMPEG_PATH}")
    print(f"FFprobe路径: {FFPROBE_PATH}")
    print()
    
    info = check_ffmpeg()
    if info['available']:
        print(f"✅ FFmpeg可用")
        print(f"   路径: {info['path']}")
        print(f"   版本: {info['version']}")
        print(f"   libass: {'✅ 已启用' if info['has_libass'] else '❌ 未启用'}")
    else:
        print(f"❌ FFmpeg不可用")
        print(f"   尝试路径: {info['path']}")
