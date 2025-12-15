import subprocess
import os
import sys
import shutil
import tempfile

# 导入FFmpeg路径配置
try:
    from ffmpeg_config import get_ffmpeg_path, get_ffprobe_path
    FFMPEG_CMD = get_ffmpeg_path()
    FFPROBE_CMD = get_ffprobe_path()
except ImportError:
    FFMPEG_CMD = "ffmpeg"
    FFPROBE_CMD = "ffprobe"

def normalize_path_for_ffmpeg(path):
    """标准化路径以适配FFmpeg的subtitles滤镜"""
    # 转换为绝对路径
    path = os.path.abspath(path)
    
    # Windows路径处理 - 使用正斜杠，这在FFmpeg中最兼容
    if sys.platform == "win32":
        path = path.replace('\\', '/')
    
    return path

def get_windows_font_path():
    """获取Windows系统中的中文字体路径"""
    # 优先使用的字体列表
    fonts = [
        "msyh.ttc",      # 微软雅黑 (TTC)
        "msyh.ttf",      # 微软雅黑 (TTF)
        "simhei.ttf",    # 黑体
        "simsun.ttc",    # 宋体
        "arial.ttf"      # 英文Fallback
    ]
    
    font_dir = "C:/Windows/Fonts"
    
    for font in fonts:
        font_path = os.path.join(font_dir, font)
        if os.path.exists(font_path):
            # 转换为正斜杠，适配FFmpeg
            return font_path.replace('\\', '/')
            
    return None

def srt_time_to_ass(time_str):
    """将SRT时间格式 (00:00:00,000) 转换为 ASS时间格式 (0:00:00.00)"""
    try:
        parts = time_str.replace(',', '.').split(':')
        h = int(parts[0])
        m = int(parts[1])
        s_parts = parts[2].split('.')
        s = int(s_parts[0])
        ms = int(s_parts[1]) if len(s_parts) > 1 else 0
        
        # ASS 时间格式为 h:mm:ss.cs (cs是 centiseconds, 10ms)
        return f"{h}:{m:02d}:{s:02d}.{ms//10:02d}"
    except:
        return time_str

def copy_to_temp_ascii_path(file_path):
    """将包含中文的文件复制到临时的ASCII路径"""
    # 转换为绝对路径进行检查
    abs_path = os.path.abspath(file_path)
    
    try:
        abs_path.encode('ascii')
        return file_path, None  # 绝对路径是ASCII，不需要复制
    except UnicodeEncodeError:
        # 绝对路径包含非ASCII字符，需要复制到临时目录
        temp_dir = tempfile.mkdtemp()
        file_ext = os.path.splitext(file_path)[1]
        temp_file = os.path.join(temp_dir, f"temp_file{file_ext}")
        
        # 复制文件
        shutil.copy2(file_path, temp_file)
        print(f"🔄 中文路径处理: {os.path.basename(file_path)} -> {temp_file}")
        return temp_file, temp_dir

def cleanup_temp_files(temp_dir):
    """清理临时文件"""
    if temp_dir and os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir)
            print(f"🧹 已清理临时目录: {temp_dir}")
        except Exception as e:
            print(f"⚠️ 清理临时文件时出错: {e}")

def get_video_info(video_path):
    """获取视频分辨率信息"""
    try:
        cmd = [
            FFPROBE_CMD, 
            "-v", "error", 
            "-select_streams", "v:0", 
            "-show_entries", "stream=width,height", 
            "-of", "csv=s=x:p=0", 
            video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            parts = result.stdout.strip().split('x')
            if len(parts) == 2:
                return int(parts[0]), int(parts[1])
    except Exception as e:
        print(f"⚠️ 获取视频分辨率失败: {e}")
    return 1280, 720  # 默认 720p

def convert_srt_to_ass(srt_file, style_options=None, video_width=1280, video_height=720):
    """
    将SRT字幕文件转换为ASS格式，包含自定义样式
    根据视频分辨率动态缩放字号和边框
    """
    try:
        # 计算缩放比例 (相对于 720p 的基准)
        # 如果用户在UI上看着 720p 的预览觉得 24号字合适，
        # 那么在 1080p 视频上应该自动变成 36号字
        scale_factor = video_height / 720.0
        
        # 默认样式
        style = {
            'font_family': 'Microsoft YaHei',
            'font_size': int(24 * scale_factor),      # 动态缩放
            'font_color': '&H00FFFFFF',
            'outline_color': '&H00000000',
            'outline_width': max(1, int(2 * scale_factor)), # 动态缩放
            'shadow_width': max(0, int(1 * scale_factor)),  # 动态缩放
            'alignment': 2,
            'margin_v': int(20 * scale_factor)        # 动态缩放
        }
        
        # 更新样式配置
        if style_options:
            # 颜色转换 hex -> ASS
            def hex_to_ass_color(hex_color):
                if not hex_color or not hex_color.startswith('#'): return '&H00FFFFFF'
                r = hex_color[1:3]
                g = hex_color[3:5]
                b = hex_color[5:7]
                return f"&H00{b}{g}{r}"
            
            if 'font_family' in style_options: 
                style['font_family'] = style_options.get('font_family', 'Microsoft YaHei')
            
            if 'font_size' in style_options: 
                # 获取用户设定的字号，并应用缩放
                base_size = int(style_options.get('font_size', 24))
                style['font_size'] = int(base_size * scale_factor)
                
            if 'font_color' in style_options: 
                style['font_color'] = hex_to_ass_color(style_options.get('font_color'))
                
            if 'outline_color' in style_options: 
                style['outline_color'] = hex_to_ass_color(style_options.get('outline_color'))
                
            if 'outline_width' in style_options: 
                base_outline = int(style_options.get('outline_width', 1))
                style['outline_width'] = max(1, int(base_outline * scale_factor))
            
            # 位置映射
            pos_map = {
                '底部居中': 2, 'Bottom Center': 2,
                '顶部居中': 8, 'Top Center': 8,
                '左下': 1, 'Bottom Left': 1,
                '右下': 3, 'Bottom Right': 3,
                '左上': 7, 'Top Left': 7,
                '右上': 9, 'Top Right': 9,
                '中部居中': 5, 'Center': 5
            }
            pos = style_options.get('position', '底部居中')
            style['alignment'] = pos_map.get(pos, 2)

        # 读取SRT文件
        with open(srt_file, 'r', encoding='utf-8') as f:
            srt_content = f.read()

        # 解析SRT
        import re
        pattern = r'(\d+)\n([\d:,]+) --> ([\d:,]+)\n(.*?)(?=\n\d+\n|\n*$)'
        matches = re.findall(pattern, srt_content, re.DOTALL)

        if not matches:
            print("⚠️ SRT解析为空")
            return None, None

        # 生成ASS头部
        # 关键修复: PlayResX/Y 设为实际视频分辨率以保证绝对定位和大小正确
        header = f"""[Script Info]
Title: Auto Generated Subtitle
ScriptType: v4.00+
Collisions: Normal
PlayResX: {video_width}
PlayResY: {video_height}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style['font_family']},{style['font_size']},{style['font_color']},{style['font_color']},{style['outline_color']},{style['outline_color']},-1,0,0,0,100,100,0,0,1,{style['outline_width']},{style['shadow_width']},{style['alignment']},10,10,{style['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        
        # 生成ASS内容
        temp_dir = tempfile.mkdtemp()
        ass_file = os.path.join(temp_dir, "temp_subtitle.ass")
        
        with open(ass_file, 'w', encoding='utf-8-sig') as f: # utf-8-sig 对于某些播放器兼容性更好
            f.write(header)
            for _, start, end, text in matches:
                start_ass = srt_time_to_ass(start)
                end_ass = srt_time_to_ass(end)
                # 清理文本: 移除HTML标签，把换行转为 \N
                clean_text = re.sub(r'<[^>]+>', '', text).strip().replace('\n', '\\N')
                f.write(f"Dialogue: 0,{start_ass},{end_ass},Default,,0,0,0,,{clean_text}\n")
        
        print(f"✅ 自定义ASS生成成功: {ass_file}")
        return ass_file, temp_dir

    except Exception as e:
        print(f"⚠️ 自定义ASS生成失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return None, None

def parse_srt_to_drawtext(srt_file):
    """解析SRT文件并生成drawtext滤镜命令"""
    try:
        with open(srt_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 简单的SRT解析
        import re
        pattern = r'(\d+)\n([\d:,]+) --> ([\d:,]+)\n(.*?)(?=\n\d+\n|\n*$)'
        matches = re.findall(pattern, content, re.DOTALL)
        
        if not matches:
            return None
        
        # 转换时间格式
        def srt_time_to_seconds(time_str):
            time_str = time_str.replace(',', '.')
            h, m, s = time_str.split(':')
            return float(h) * 3600 + float(m) * 60 + float(s)
        
        # 改进的文本转义函数
        def escape_drawtext(text):
            """对drawtext滤镜进行更robust的文本转义，保留行分隔用于双语上下行显示"""
            # 保留换行为 \n，让两种语言分行显示；去除回车
            text = text.replace('\r', '')
            # 转义换行给drawtext
            text = text.replace('\n', r'\n')
            text = text.strip()
            
            # 转义特殊字符 - 按照FFmpeg drawtext滤镜要求
            escape_chars = {
                "'": "\\'",      # 单引号
                '"': '\\"',      # 双引号  
                ':': '\\:',      # 冒号
                '\\': '\\\\',    # 反斜杠
                '[': '\\[',      # 方括号
                ']': '\\]',      # 方括号
                ',': '\\,',      # 逗号
                ';': '\\;',      # 分号
                '=': '\\=',      # 等号
            }
            
            for char, escaped in escape_chars.items():
                text = text.replace(char, escaped)
            
            # 限制文本长度，避免过长的滤镜命令
            if len(text) > 200:
                text = text[:197] + "..."
            
            return text
        
        # 生成drawtext滤镜 - 限制数量避免命令过长
        drawtext_filters = []
        max_subtitles = 200  # 限制最大字幕数量
        
        for i, (num, start_time, end_time, text) in enumerate(matches[:max_subtitles]):
            try:
                start_sec = srt_time_to_seconds(start_time)
                end_sec = srt_time_to_seconds(end_time)
                
                # 清理和转义文本
                clean_text = escape_drawtext(text)
                
                if not clean_text:  # 跳过空文本
                    continue
                
                # 使用更安全的drawtext参数格式
                drawtext = f"drawtext=text={clean_text}:fontsize=20:fontcolor=white:bordercolor=black:borderw=1:x=(w-text_w)/2:y=h-text_h-30:enable=between(t\\,{start_sec}\\,{end_sec})"
                drawtext_filters.append(drawtext)
                
            except Exception as e:
                print(f"⚠️ 跳过问题字幕条目 {i+1}: {e}")
                continue
        
        # 组合所有滤镜
        if drawtext_filters:
            combined_filter = ','.join(drawtext_filters)
            # 检查总长度，如果过长则返回None使用备用方案
            if len(combined_filter) > 8000:
                print(f"⚠️ drawtext滤镜命令过长 ({len(combined_filter)} 字符)，将使用备用方案")
                return None
            return combined_filter
        
        return None
        
    except Exception as e:
        print(f"⚠️ 解析SRT文件失败: {str(e)}")
        return None

def run(video_file, subtitle_file, output_file, hard_subtitle=True, style_options=None):
    """
    将字幕嵌入视频
    
    Args:
        video_file: 输入视频文件路径
        subtitle_file: 字幕文件路径
        output_file: 输出视频文件路径
        hard_subtitle: True=硬字幕(烧录到画面), False=软字幕(可切换)
        style_options: 字幕样式选项
    
    Returns:
        bool: 是否成功
    """
    temp_subtitle_dir = None
    temp_video_dir = None
    ass_temp_dir = None  # 初始化变量防止引用错误


    try:
        # 1. 验证输入文件
        if not os.path.exists(video_file):
            raise FileNotFoundError(f"视频文件不存在: {video_file}")
        if not os.path.exists(subtitle_file):
            raise FileNotFoundError(f"字幕文件不存在: {subtitle_file}")
        
        if os.path.getsize(subtitle_file) == 0:
            print("⚠️ 警告：字幕文件为空，无法嵌入字幕")
            return False
        
        output_dir = os.path.dirname(output_file)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # 2. 处理中文路径 - 创建临时文件
        # (FFmpeg 甚至在 -i 参数中有时也会因为编码问题找不到中文路径，所以这一步很好，保留)
        temp_subtitle, temp_subtitle_dir = copy_to_temp_ascii_path(subtitle_file)
        temp_video, temp_video_dir = copy_to_temp_ascii_path(video_file)
        
        # 创建一个临时输出文件路径 (同在 temp_video_dir 下，避免中文输出路径问题)
        temp_output = os.path.join(temp_video_dir, "temp_output.mp4")

        print(f"📋 调试信息:")
        print(f"   原始视频: {video_file}")
        print(f"   临时视频: {temp_video}")
        print(f"   临时字幕: {temp_subtitle}")

        if hard_subtitle:
            print("🔥 硬字幕模式：将字幕烧录到视频画面中")
            
            # 获取视频分辨率以适配ASS样式
            v_width, v_height = get_video_info(video_file)
            print(f"   视频分辨率: {v_width}x{v_height}")
            
            # ====== ASS 转换 ======
            ass_file, ass_temp_dir = convert_srt_to_ass(temp_subtitle, style_options, v_width, v_height)
            
            if ass_file:
                print("   方法1 (首选): 使用ASS滤镜 + 自定义样式烧录字幕...")
                
                try:
                    # ====== 核心修复区 - 使用 cwd 方法 ======
                    # 关键: 在ASS文件所在目录运行FFmpeg，滤镜只使用文件名，避免所有路径转义问题
                    
                    ass_dir = os.path.dirname(ass_file)
                    ass_filename = os.path.basename(ass_file)  # 只取文件名: temp_subtitle.ass
                    
                    # 输入输出使用绝对路径 + 正斜杠
                    video_path_abs = os.path.abspath(temp_video).replace('\\', '/')
                    output_path_abs = os.path.abspath(temp_output).replace('\\', '/')
                    
                    # 滤镜只使用文件名，不需要任何转义！
                    filter_arg = f"subtitles={ass_filename}"

                    cmd = [
                        FFMPEG_CMD, '-y',
                        '-i', video_path_abs,
                        '-vf', filter_arg,
                        '-c:v', 'libx264',
                        '-preset', 'ultrafast',
                        '-c:a', 'copy',
                        output_path_abs
                    ]
                    
                    print(f"🚀 执行ASS烧录命令...")
                    print(f"   滤镜: {filter_arg}")
                    print(f"   工作目录: {ass_dir}")
                    
                    result = subprocess.run(
                        cmd,
                        cwd=ass_dir,  # 关键: 在ASS目录运行
                        capture_output=True,
                        text=True,
                        encoding='utf-8',
                        errors='replace'
                    )
                    
                    if result.returncode == 0:
                        # 检查文件是否真的生成
                        if os.path.exists(temp_output) and os.path.getsize(temp_output) > 0:
                            print(f"✅ ASS硬字幕烧录成功")
                            # 将临时输出移动到用户指定的最终路径
                            shutil.copy2(temp_output, output_file)
                            
                            # 清理临时文件
                            try:
                                os.remove(temp_output)
                                cleanup_temp_files(ass_temp_dir)
                                cleanup_temp_files(temp_subtitle_dir) # 清理字幕临时
                                cleanup_temp_files(temp_video_dir)    # 清理视频临时
                            except Exception as e:
                                print(f"⚠️ 清理临时文件时由小错误: {e}")
                                
                            print(f"✅ 文件已保存: {output_file}")
                            return True
                        else:
                             print("⚠️ FFmpeg 返回成功但输出文件不存在或为空。")
                             print(f"Stderr: {result.stderr}")
                             return False
                    else:
                        print(f"⚠️ ASS方法失败 (code={result.returncode})")
                        # 打印更多日志以便排查
                        print(f"错误详情:\n{result.stderr}")
                        cleanup_temp_files(ass_temp_dir)
                        return False
                        
                except Exception as e:
                    print(f"⚠️ ASS方法执行过程中发生异常: {e}")
                    cleanup_temp_files(ass_temp_dir)
                    import traceback
                    traceback.print_exc()
                    return False
            else:
                print("❌ ASS转换失败，无法烧录字幕")
                return False
        else:
            # 软字幕模式 - 将字幕作为独立轨道封装到视频中
            print("📋 软字幕模式：将字幕嵌入为可选轨道")
            
            # 创建临时输出文件路径
            temp_output = os.path.join(temp_video_dir, "temp_output.mp4")
            
            cmd = [
                FFMPEG_CMD, '-y',
                '-i', temp_video,
                '-i', temp_subtitle,
                '-c:v', 'copy',          # 复制视频流
                '-c:a', 'copy',          # 复制音频流
                '-c:s', 'mov_text',      # 字幕编码为mov_text格式
                '-map', '0:v',           # 映射视频流
                '-map', '0:a?',          # 映射音频流（如果存在）
                '-map', '1:s',           # 映射字幕流
                temp_output
            ]
            
            print(f"🚀 执行软字幕FFmpeg命令: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace'
            )
            
            if result.returncode == 0 and os.path.exists(temp_output) and os.path.getsize(temp_output) > 0:
                # 将临时输出复制到最终路径
                shutil.copy2(temp_output, output_file)
                print(f"✅ 软字幕嵌入成功: {output_file}")
                try:
                    os.remove(temp_output)
                except:
                    pass
                return True
            else:
                print(f"❌ 软字幕嵌入失败:")
                print(f"   错误代码: {result.returncode}")
                print(f"   错误信息: {result.stderr}")
                return False

    except Exception as global_e:
        print(f"❌ 严重错误: {global_e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        # 清理临时文件
        cleanup_temp_files(temp_subtitle_dir)
        cleanup_temp_files(temp_video_dir)
        if ass_temp_dir:
            cleanup_temp_files(ass_temp_dir)

def run_with_bilingual_subtitle(video_file, original_subtitle, translated_subtitle, output_file, original_lang="eng", translated_lang="chi"):
    """
    嵌入双语字幕（上下对照）
    
    Args:
        video_file: 输入视频文件路径
        original_subtitle: 原始语言字幕路径
        translated_subtitle: 翻译后字幕路径
        output_file: 输出视频文件路径
        original_lang: 原始字幕语言代码 (ISO 639-2，如'eng'为英文)
        translated_lang: 翻译字幕语言代码 (ISO 639-2，如'chi'为中文)
    
    Returns:
        bool: 是否成功
    """
    temp_video_dir = None
    temp_original_dir = None
    temp_translated_dir = None
    try:
        # 验证输入文件
        if not os.path.exists(video_file):
            raise FileNotFoundError(f"视频文件不存在: {video_file}")
        if not os.path.exists(original_subtitle):
            raise FileNotFoundError(f"原始字幕文件不存在: {original_subtitle}")
        if not os.path.exists(translated_subtitle):
            raise FileNotFoundError(f"翻译字幕文件不存在: {translated_subtitle}")
        
        # 检查字幕文件是否为空
        if os.path.getsize(original_subtitle) == 0:
            print("⚠️ 警告：原始字幕文件为空，无法嵌入字幕")
            return False
        if os.path.getsize(translated_subtitle) == 0:
            print("⚠️ 警告：翻译字幕文件为空，无法嵌入字幕")
            return False
        
        # 确保输出目录存在
        output_dir = os.path.dirname(output_file)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # 处理中文路径 - 所有文件都需要处理
        temp_video, temp_video_dir = copy_to_temp_ascii_path(video_file)
        temp_original, temp_original_dir = copy_to_temp_ascii_path(original_subtitle)
        temp_translated, temp_translated_dir = copy_to_temp_ascii_path(translated_subtitle)
        
        print(f"🌐 双语字幕模式：")
        print(f"   原始字幕语言: {original_lang}")
        print(f"   翻译字幕语言: {translated_lang}")
        print(f"   临时视频路径: {temp_video}")
        print(f"   临时原始字幕: {temp_original}")
        print(f"   临时翻译字幕: {temp_translated}")
        
        # 双语字幕嵌入 - 使用软字幕方式，支持播放器切换
        cmd = [
            FFMPEG_CMD, '-y',
            '-i', temp_video,
            '-i', temp_original,     # 原始字幕
            '-i', temp_translated,   # 翻译字幕
            '-c:v', 'copy',          # 复制视频流
            '-c:a', 'copy',          # 复制音频流
            '-c:s', 'mov_text',      # 字幕编码
            '-map', '0:v',           # 映射视频流
            '-map', '0:a',           # 映射音频流
            '-map', '1:s',           # 映射原始字幕流
            '-map', '2:s',           # 映射翻译字幕流
            '-metadata:s:s:0', f'language={original_lang}',    # 使用ISO 639-2标准语言代码
            '-metadata:s:s:1', f'language={translated_lang}',  # 使用ISO 639-2标准语言代码
            output_file
        ]
        
        print(f"🚀 执行双语字幕FFmpeg命令: {' '.join(cmd)}")
        
        result = subprocess.run(
            cmd, 
            capture_output=True, 
            text=True,
            encoding='utf-8'
        )
        
        if result.returncode == 0:
            print(f"✅ 双语字幕嵌入成功: {output_file}")
            print(f"   包含语言轨道: {original_lang}(原始) + {translated_lang}(翻译)")
            return True
        else:
            print(f"❌ 双语字幕嵌入失败:")
            print(f"   错误代码: {result.returncode}")
            print(f"   错误信息: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ 双语字幕嵌入过程中发生错误: {str(e)}")
        return False
    finally:
        # 清理临时文件
        cleanup_temp_files(temp_video_dir)
        cleanup_temp_files(temp_original_dir)
        cleanup_temp_files(temp_translated_dir)

# 示例用法和测试代码（注释掉）
# if __name__ == "__main__":
#     # 单语字幕测试
#     video_file = r'test_video.mp4'
#     subtitle_file = r'test_subtitle.srt'
#     output_file = r'output_with_subtitle.mp4'
#     
#     # 硬字幕测试
#     run(video_file, subtitle_file, output_file, hard_subtitle=True)
#     
#     # 软字幕测试
#     run(video_file, subtitle_file, 'output_soft_subtitle.mp4', hard_subtitle=False)
#     
#     # 双语字幕测试
#     run_with_bilingual_subtitle(video_file, subtitle_file, 'translated_subtitle.srt', 
#                                'output_bilingual.mp4', original_lang="eng", translated_lang="chi")

def translate_subtitle_content(subtitle_content, conversion_type):
    """翻译字幕内容 - 改进版：将断句合并为完整句子翻译，提高翻译准确性"""
    try:
        # 导入翻译函数
        from Baidu_Text_transAPI import translate
        
        # 解析字幕文件
        import re
        subtitle_pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\n*$)'
        matches = re.findall(subtitle_pattern, subtitle_content, re.DOTALL)
        
        if not matches:
            return subtitle_content  # 如果解析失败，返回原内容
        
        # 确定翻译方向
        if conversion_type == "中文转英文":
            from_lang = 'zh'
            to_lang = 'en'
            sentence_end_pattern = r'[。！？]'
        elif conversion_type == "英文转中文":
            from_lang = 'en' 
            to_lang = 'zh'
            sentence_end_pattern = r'[.!?]'
        else:
            return subtitle_content  # 不需要翻译
        
        # ====== 步骤1: 将连续字幕分组为完整句子 ======
        sentence_groups = []  # [(start_idx, end_idx, combined_text, time_ranges)]
        current_group_start = 0
        current_text = ""
        current_time_ranges = []
        
        for i, (index, start_time, end_time, text) in enumerate(matches):
            clean_text = text.strip().replace('\n', ' ')
            current_text += " " + clean_text if current_text else clean_text
            current_time_ranges.append((index, start_time, end_time, clean_text))
            
            # 检查是否是句子结尾
            if re.search(sentence_end_pattern + r'\s*$', clean_text):
                # 句子结束，保存当前组
                sentence_groups.append({
                    'start_idx': current_group_start,
                    'end_idx': i,
                    'combined_text': current_text.strip(),
                    'entries': current_time_ranges
                })
                current_group_start = i + 1
                current_text = ""
                current_time_ranges = []
        
        # 处理最后一个未完成的句子
        if current_text:
            sentence_groups.append({
                'start_idx': current_group_start,
                'end_idx': len(matches) - 1,
                'combined_text': current_text.strip(),
                'entries': current_time_ranges
            })
        
        # ====== 步骤2: 翻译每个句子组 ======
        translated_lines = []
        
        for group in sentence_groups:
            combined_text = group['combined_text']
            entries = group['entries']
            
            if combined_text:
                try:
                    # 整句翻译
                    translated_sentence = translate(combined_text, from_lang, to_lang)
                    if not translated_sentence:
                        translated_sentence = combined_text
                except Exception as e:
                    print(f"翻译句子失败: {e}")
                    translated_sentence = combined_text
                
                # ====== 步骤3: 按字符比例切分翻译结果到各个字幕段 ======
                if len(entries) == 1:
                    # 只有一个条目，直接使用翻译结果
                    idx, start, end, _ = entries[0]
                    translated_entry = f"{idx}\n{start} --> {end}\n{translated_sentence}\n"
                    translated_lines.append(translated_entry)
                else:
                    # 多个条目，按原文字符比例切分
                    total_chars = sum(len(e[3]) for e in entries)
                    translated_chars = list(translated_sentence)
                    trans_len = len(translated_chars)
                    
                    char_cursor = 0
                    for j, (idx, start, end, orig_text) in enumerate(entries):
                        orig_ratio = len(orig_text) / total_chars if total_chars > 0 else 1/len(entries)
                        
                        if j == len(entries) - 1:
                            # 最后一段，使用所有剩余字符
                            segment_text = ''.join(translated_chars[char_cursor:])
                        else:
                            # 按比例切分
                            segment_len = max(1, int(trans_len * orig_ratio))
                            segment_text = ''.join(translated_chars[char_cursor:char_cursor + segment_len])
                            char_cursor += segment_len
                        
                        translated_entry = f"{idx}\n{start} --> {end}\n{segment_text}\n"
                        translated_lines.append(translated_entry)
            else:
                # 空文本，保留原结构
                for idx, start, end, orig_text in entries:
                    translated_entry = f"{idx}\n{start} --> {end}\n{orig_text}\n"
                    translated_lines.append(translated_entry)
        
        return '\n'.join(translated_lines)
        
    except Exception as e:
        print(f"翻译字幕内容失败: {e}")
        import traceback
        traceback.print_exc()
        return subtitle_content  # 出错时返回原内容

def create_bilingual_subtitle_file(original_subtitle_path, converted_subtitle_path, bilingual_subtitle_path, conversion_type):
    """创建双语字幕文件
    
    Args:
        original_subtitle_path: 原始字幕文件路径
        converted_subtitle_path: 转换后字幕文件路径
        bilingual_subtitle_path: 双语字幕文件输出路径
        conversion_type: 转换类型 ("中文转英文" 或 "英文转中文")
    
    Returns:
        bool: 创建成功返回True，失败返回False
    """
    try:
        import re
        import os
        
        print(f"开始创建双语字幕，转换类型: {conversion_type}")
        
        # 读取原始字幕内容
        if not os.path.exists(original_subtitle_path):
            print(f"❌ 原始字幕文件不存在: {original_subtitle_path}")
            return False
            
        with open(original_subtitle_path, 'r', encoding='utf-8') as f:
            original_content = f.read()
        
        # 读取转换后字幕内容（如果存在）
        if converted_subtitle_path and os.path.exists(converted_subtitle_path):
            with open(converted_subtitle_path, 'r', encoding='utf-8') as f:
                translated_content = f.read()
        else:
            # 如果没有转换后的字幕，则直接翻译原始内容
            translated_content = translate_subtitle_content(original_content, conversion_type)
        
        # 解析字幕
        subtitle_pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\n*$)'
        original_matches = re.findall(subtitle_pattern, original_content, re.DOTALL)
        translated_matches = re.findall(subtitle_pattern, translated_content, re.DOTALL)
        
        if not original_matches:
            print("❌ 无法解析原始字幕格式")
            return False
        
        if len(original_matches) != len(translated_matches):
            print(f"⚠️ 字幕条目数量不匹配: 原始({len(original_matches)}) vs 翻译({len(translated_matches)})")
            # 当数量不匹配时，以较少的为准
            min_length = min(len(original_matches), len(translated_matches))
            original_matches = original_matches[:min_length]
            translated_matches = translated_matches[:min_length]
        
        # 创建双语字幕
        bilingual_entries = []
        
        for orig_match, trans_match in zip(original_matches, translated_matches):
            orig_index, orig_start, orig_end, orig_text = orig_match
            trans_index, trans_start, trans_end, trans_text = trans_match
            
            orig_text = orig_text.strip()
            trans_text = trans_text.strip()
            
            # 根据转换类型决定上下顺序
            if conversion_type == "中文转英文":
                # 中文在上，英文在下
                bilingual_text = f"{orig_text}\n{trans_text}"
            elif conversion_type == "英文转中文":
                # 英文在上，中文在下  
                bilingual_text = f"{orig_text}\n{trans_text}"
            else:
                bilingual_text = orig_text
                
            # 构建双语SRT条目
            entry = f"{orig_index}\n{orig_start} --> {orig_end}\n{bilingual_text}\n"
            bilingual_entries.append(entry)
        
        # 确保输出目录存在
        bilingual_dir = os.path.dirname(bilingual_subtitle_path)
        if bilingual_dir and not os.path.exists(bilingual_dir):
            os.makedirs(bilingual_dir, exist_ok=True)
        
        # 保存双语字幕文件
        with open(bilingual_subtitle_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(bilingual_entries))
        
        print(f"✅ 双语字幕文件已创建: {bilingual_subtitle_path}")
        return True
        
    except Exception as e:
        print(f"❌ 创建双语字幕失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def run_with_bilingual_subtitle_enhanced(video_file, original_subtitle_file, converted_subtitle_file, output_file, conversion_type, subtitle_mode="硬字幕（烧录到视频）", style_options=None):
    """
    增强版双语字幕嵌入函数，整合字幕创建和视频嵌入
    
    Args:
        video_file: 输入视频文件路径
        original_subtitle_file: 原始字幕文件路径  
        converted_subtitle_file: 转换后字幕文件路径（可选）
        output_file: 输出视频文件路径
        conversion_type: 转换类型 ("中文转英文" 或 "英文转中文")
        subtitle_mode: 字幕模式（"硬字幕（烧录到视频）" 或 "软字幕（可选显示）"）
    
    Returns:
        dict: 包含处理结果和相关文件路径的字典
    """
    try:
        import os
        import tempfile
        
        print(f"🌐 开始双语字幕处理：{conversion_type}")
        
        # 确定语言代码
        if conversion_type == "中文转英文":
            original_lang = "chi"  # 中文原始
            translated_lang = "eng"  # 英文翻译
        else:  # 英文转中文
            original_lang = "eng"  # 英文原始
            translated_lang = "chi"  # 中文翻译
        
        # 生成临时双语字幕文件
        temp_bilingual_dir = tempfile.mkdtemp(prefix="bilingual_subtitle_")
        temp_bilingual_file = os.path.join(temp_bilingual_dir, "bilingual_subtitle.srt")
        
        # 创建双语字幕文件
        bilingual_success = create_bilingual_subtitle_file(
            original_subtitle_file,
            converted_subtitle_file,
            temp_bilingual_file,
            conversion_type
        )
        
        if not bilingual_success or not os.path.exists(temp_bilingual_file):
            print("❌ 双语字幕文件创建失败")
            cleanup_temp_files(temp_bilingual_dir)
            return {
                'success': False,
                'error': '双语字幕文件创建失败',
                'output_file': None,
                'bilingual_subtitle_file': None
            }
        
        # 根据字幕模式选择嵌入方式
        if subtitle_mode == "硬字幕（烧录到视频）":
            # 硬字幕模式：将双语字幕烧录到视频
            success = run(video_file, temp_bilingual_file, output_file, hard_subtitle=True, style_options=style_options)
        else:
            # 软字幕模式：如果有两个独立字幕文件，使用双轨道方式
            if converted_subtitle_file and os.path.exists(converted_subtitle_file):
                success = run_with_bilingual_subtitle(
                    video_file,
                    original_subtitle_file,
                    converted_subtitle_file,
                    output_file,
                    original_lang=original_lang,
                    translated_lang=translated_lang
                )
            else:
                # 否则使用单个双语字幕文件
                success = run(video_file, temp_bilingual_file, output_file, hard_subtitle=False)
        
        # 生成最终双语字幕文件路径
        video_dir = os.path.dirname(output_file)
        video_name = os.path.splitext(os.path.basename(output_file))[0]
        conversion_suffix = conversion_type.replace("转", "_to_").replace("中文", "cn").replace("英文", "en")
        final_bilingual_subtitle = os.path.join(video_dir, f"{video_name}_{conversion_suffix}_bilingual.srt")
        
        # 复制双语字幕文件到最终位置
        bilingual_subtitle_saved = False
        try:
            import shutil
            shutil.copy2(temp_bilingual_file, final_bilingual_subtitle)
            bilingual_subtitle_saved = True
            print(f"📋 双语字幕文件已保存: {final_bilingual_subtitle}")
        except Exception as e:
            print(f"⚠️ 双语字幕文件保存失败: {e}")
        
        # 清理临时文件
        cleanup_temp_files(temp_bilingual_dir)
        
        return {
            'success': success,
            'output_file': output_file if success else None,
            'bilingual_subtitle_file': final_bilingual_subtitle if bilingual_subtitle_saved else None,
            'subtitle_mode': subtitle_mode,
            'conversion_type': conversion_type
        }
        
    except Exception as e:
        print(f"❌ 双语字幕处理失败: {str(e)}")
        import traceback
        traceback.print_exc()
        if 'temp_bilingual_dir' in locals():
            cleanup_temp_files(temp_bilingual_dir)
        return {
            'success': False,
            'error': str(e),
            'output_file': None,
            'bilingual_subtitle_file': None
        }
