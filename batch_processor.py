# -*- coding: utf-8 -*-
"""
批量处理模块 v1.0 (增强版)
支持批量处理多个视频文件
- 新增智能转换功能
- 支持语音参数配置
- 完善错误处理和进度显示
- 增强滑块组件支持
- 图标和色彩优化
"""

import os
import sys
import json
import threading
import re
import time
import tempfile
import uuid
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
# 语音试听功能依赖检查
try:
    from PyQt5.QtMultimedia import QSoundEffect
    QT_MULTIMEDIA_AVAILABLE = True
except ImportError:
    QT_MULTIMEDIA_AVAILABLE = False
    print("⚠️ PyQt5.QtMultimedia 不可用，批处理语音试听功能将使用系统默认播放器")
from PyQt5.QtCore import QUrl

# 导入处理模块
import addNewSound
import addSrt
import video_to_txt
import voice_get_text
# 移除冗余模块，统一使用 unified_speech_synthesis
import unified_speech_synthesis
import generateWav

# 导入UI组件
from enhanced_UI import EnhancedSlider

# 导入配置管理器

import config_manager
CONFIG_MANAGER_AVAILABLE = True

# ============ 优化1: 处理阶段图标 ============
STAGE_ICONS = {
    "提取音频": "🎵",
    "语音识别": "🎤",
    "翻译": "🌐",
    "语音合成": "🔊",
    "字幕嵌入": "📝"
}

# ============ 优化2: 处理步骤的时间权重（百分比）============
# 用于更准确地计算进度条
STEP_WEIGHTS = {
    "提取音频": 5,      # 5% - 很快
    "语音识别": 40,     # 40% - 最耗时
    "翻译": 10,         # 10% - 较快
    "语音合成": 30,     # 30% - 耗时
    "字幕嵌入": 15      # 15% - 中等
}


# ============ 优化7: 心跳线程 - 显示动画提示程序正在运行 ============
class HeartbeatWorker(QThread):
    """心跳线程，定期发送信号显示处理中的动画"""
    tick = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.is_running = True
    
    def run(self):
        dots = 0
        animations = ["", ".", "..", "..."]
        while self.is_running:
            message = "处理中" + animations[dots % 4]
            self.tick.emit(message)
            dots += 1
            time.sleep(0.5)
    
    def stop(self):
        self.is_running = False


class VoicePreviewWorker(QThread):
    """后台生成试听音频的线程（带缓存机制）"""
    completed = pyqtSignal(str)  # 生成的音频文件路径
    failed = pyqtSignal(str)

    def __init__(self, sample_text, voice_type, speed, volume, quality, parent=None):
        super().__init__(parent)
        self.sample_text = sample_text
        self.voice_type = voice_type
        self.speed = speed
        self.volume = volume
        self.quality = quality

        # 创建缓存键
        self.cache_key = self._generate_cache_key()
        self.cache_file = os.path.join(tempfile.gettempdir(), f"voice_cache_{self.cache_key}.wav")

        # 检查缓存是否存在
        if os.path.exists(self.cache_file):
            # 使用缓存文件
            self.output_path = self.cache_file
            print(f"🎵 使用语音缓存: {self.cache_key}")
        else:
            # 生成新文件
            self.output_path = os.path.join(tempfile.gettempdir(), f"voice_preview_{uuid.uuid4().hex}.wav")

    def _generate_cache_key(self):
        """生成缓存键"""
        import hashlib
        # 基于文本内容、语音参数生成唯一键
        cache_str = f"{self.sample_text}_{self.voice_type}_{self.speed}_{self.volume}_{self.quality}"
        return hashlib.md5(cache_str.encode('utf-8')).hexdigest()[:16]

    def run(self):
        try:
            # 如果已有缓存，直接使用
            if os.path.exists(self.cache_file):
                self.completed.emit(self.cache_file)
                return

            synthesis = unified_speech_synthesis.UnifiedSpeechSynthesis()
            success = synthesis.synthesize_text(
                self.sample_text,
                self.output_path,
                voice_type=self.voice_type,
                speed=self.speed,
                volume=self.volume,
                quality=self.quality
            )
            if success and os.path.exists(self.output_path):
                # 保存到缓存
                try:
                    import shutil
                    shutil.copy2(self.output_path, self.cache_file)
                    print(f"💾 语音试听已缓存: {self.cache_key}")
                except Exception as e:
                    print(f"⚠️ 缓存保存失败: {e}")

                self.completed.emit(self.output_path)
            else:
                raise Exception("语音试听生成失败")
        except Exception as exc:
            try:
                if os.path.exists(self.output_path):
                    os.remove(self.output_path)
            except Exception:
                pass
            self.failed.emit(str(exc))


class SubtitleReviewDialog(QDialog):
    """允许用户审查/编辑字幕的对话框"""

    def __init__(self, file_name, subtitle_content, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"字幕审核 - {file_name}")
        self.resize(720, 520)
        layout = QVBoxLayout(self)

        info_label = QLabel("请检查并修改字幕内容：")
        info_label.setStyleSheet("font-weight: bold; color: #333;")
        layout.addWidget(info_label)

        self.editor = QPlainTextEdit()
        self.editor.setPlainText(subtitle_content or "")
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        layout.addWidget(self.editor, 1)

        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.button(QDialogButtonBox.Ok).setText("提交")
        button_box.button(QDialogButtonBox.Cancel).setText("取消")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        # 添加导入字幕按钮
        import_btn = QPushButton("导入字幕")
        import_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogOpenButton))
        import_btn.clicked.connect(self.importSubtitle)
        
        button_layout = QHBoxLayout()
        button_layout.addWidget(import_btn)
        button_layout.addStretch()
        button_layout.addWidget(button_box)
        
        layout.addLayout(button_layout)

    def importSubtitle(self):
        """导入外部字幕文件"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "选择字幕文件", "",
                "字幕文件 (*.srt);;所有文件 (*.*)"
            )
            
            if not file_path:
                return
                
            # 读取字幕内容
            try:
                content = ""
                # 尝试不同编码
                for encoding in ['utf-8', 'gbk', 'utf-16']:
                    try:
                        with open(file_path, 'r', encoding=encoding) as f:
                            content = f.read()
                        break
                    except UnicodeDecodeError:
                        continue
                
                if not content:
                    raise Exception("无法读取文件内容（编码识别失败）")
                    
                self.editor.setPlainText(content)
                QMessageBox.information(self, "成功", "已导入外部字幕内容")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"读取字幕文件失败: {str(e)}")
                
        except Exception as e:
            print(f"导入字幕失败: {e}")

    def getText(self):
        return self.editor.toPlainText()



class BatchProcessThread(QThread):
    """批量处理线程"""
    progress = pyqtSignal(int)
    current_file = pyqtSignal(str)
    file_completed = pyqtSignal(str, bool, str)
    all_completed = pyqtSignal()
    subtitle_generated = pyqtSignal(str, str, str)  # (file_path, subtitle_type, content)
    step_progress = pyqtSignal(str, str)  # (step_name, detail_message)
    review_requested = pyqtSignal(str, str, str)  # (file_path, subtitle_file, content)
    file_progress = pyqtSignal(int)  # 当前文件的处理进度 (0-100)
    
    def __init__(self, file_list, output_dir, file_configs=None, global_config=None, concurrent_count=1, manual_subtitles=None):
        super().__init__()
        self.file_list = file_list
        self.output_dir = output_dir
        self.file_configs = file_configs or {}  # 单独配置字典
        self.global_config = global_config  # 统一配置
        self.concurrent_count = max(1, min(4, concurrent_count))  # 限制在1-4之间
        self.manual_subtitles = manual_subtitles or {}  # 手动关联的字幕 {video_path: subtitle_path}
        self.is_running = True
        
        # 每个文件的审核状态追踪
        self.files_waiting_review = {}  # {file_path: True/False} - 是否正在等待审核
        self.files_review_content = {}  # {file_path: edited_content} - 审核后的编辑内容
        self.review_events = {}  # {file_path: threading.Event()} - 每个文件的审核事件
        
        # 进度追踪（线程安全）
        self._current_file_index = 0
        self._total_files = len(file_list)
        self._file_progress = {}  # {file_path: progress_percent}
        import threading
        self._progress_lock = threading.Lock()
    
    def _emit_progress(self, file_percent, file_path=None):
        """发送当前文件进度和计算总体进度（线程安全）"""
        self.file_progress.emit(file_percent)
        
        with self._progress_lock:
            # 更新该文件的进度
            if file_path:
                self._file_progress[file_path] = file_percent
            else:
                # 如果没有指定文件，使用当前文件索引计算
                self._file_progress[self._current_file_index] = file_percent
            
            # 计算总体进度：所有文件进度之和 / (文件数 * 100) * 100
            total_progress = sum(self._file_progress.values())
            overall = int(total_progress / max(self._total_files, 1))
            self.progress.emit(overall)
        
    def detectLanguage(self, text):
        """检测文本语言（简化版）"""
        if not text:
            return "unknown"
        
        # 检测中文字符
        chinese_chars = sum(1 for char in text if '\u4e00' <= char <= '\u9fff')
        total_chars = len(text.replace(' ', '').replace('\n', ''))
        
        if total_chars == 0:
            return "unknown"
        
        chinese_ratio = chinese_chars / total_chars
        return "chinese" if chinese_ratio > 0.3 else "english"
        
    def run(self):
        try:
            total_files = len(self.file_list)
            completed_files = 0
            
            if self.concurrent_count == 1:
                # 单线程处理
                for i, video_file in enumerate(self.file_list):
                    if not self.is_running:
                        break
                    
                    success, message = self._process_file_with_config(video_file, i, total_files)
                    if success:
                        completed_files += 1
                    
                    # 更新总进度
                    progress = int((i + 1) / total_files * 100)
                    self.progress.emit(progress)
            else:
                # 多线程并发处理
                import concurrent.futures
                import queue
                
                # 创建进度队列
                progress_queue = queue.Queue()
                completed_count = 0
                
                # 工作函数，包含进度报告
                def worker(video_file, index):
                    try:
                        success, message = self._process_file_with_config(video_file, index, total_files)
                        progress_queue.put(('completed', video_file, success, message, index))
                        return success, message
                    except Exception as e:
                        error_msg = f"处理文件时发生错误: {str(e)}"
                        progress_queue.put(('completed', video_file, False, error_msg, index))
                        return False, error_msg
                
                # 使用线程池执行并发处理
                with concurrent.futures.ThreadPoolExecutor(max_workers=self.concurrent_count) as executor:
                    # 提交所有任务
                    future_to_file = {
                        executor.submit(worker, video_file, i): (video_file, i)
                        for i, video_file in enumerate(self.file_list)
                    }
                    
                    # 监控进度
                    while completed_count < total_files and self.is_running:
                        try:
                            # 检查队列中的完成通知
                            while not progress_queue.empty():
                                event_type, video_file, success, message, index = progress_queue.get_nowait()
                                if event_type == 'completed':
                                    self.file_completed.emit(video_file, success, message)
                                    completed_count += 1
                                    if success:
                                        completed_files += 1
                                    
                                    # 更新总进度
                                    progress = int(completed_count / total_files * 100)
                                    self.progress.emit(progress)
                            
                            # 短暂休眠避免CPU过度占用
                            self.msleep(100)
                            
                        except queue.Empty:
                            pass
                    
                    # 如果被停止，取消所有未完成的任务
                    if not self.is_running:
                        for future in future_to_file.keys():
                            future.cancel()
            
            print(f"批处理完成: {completed_files}/{total_files} 个文件成功处理")
            self.all_completed.emit()
        
        except Exception as e:
            print(f"批处理线程错误: {e}")
            traceback.print_exc()
    
    def _process_file_with_config(self, video_file, index, total_files):
        """处理单个文件，包含配置获取逻辑"""
        if not self.is_running:
            return False, "处理已停止"
        
        # 保存当前处理状态用于总体进度计算
        self._current_file_index = index
        self._total_files = total_files
        
        # 获取该文件的配置
        if video_file in self.file_configs:
            config = self.file_configs[video_file]
            conversion_type = config['conversion_type']
            voice_params = {
                'voice_type': config['voice_type'],
                'speed': config['speed'],
                'volume': config['volume'],
                'quality': config['quality'],
                # 字幕嵌入相关配置
                'subtitle_mode': config.get('subtitle_mode', '不嵌入字幕'),
                'generate_bilingual': config.get('generate_bilingual', False),
                'subtitle_style': config.get('subtitle_style'),
                'voice_type_cn': config.get('voice_type_cn', 'xiaoyan'),
                'voice_type_en': config.get('voice_type_en', 'x4_EnUs_Laura_education'),
            }
        else:
            # 使用全局配置
            conversion_type = self.global_config['conversion_type']
            voice_params = {
                'voice_type': self.global_config['voice_type'],
                'speed': self.global_config['speed'],
                'volume': self.global_config['volume'],
                'quality': self.global_config['quality'],
                # 字幕嵌入相关配置
                'subtitle_mode': self.global_config.get('subtitle_mode', '不嵌入字幕'),
                'generate_bilingual': self.global_config.get('generate_bilingual', False),
                'subtitle_style': self.global_config.get('subtitle_style'),
                'voice_type_cn': self.global_config.get('voice_type_cn', 'xiaoyan'),
                'voice_type_en': self.global_config.get('voice_type_en', 'x4_EnUs_Laura_education'),
            }
        
        self.current_file.emit(f"正在处理: {os.path.basename(video_file)} ({conversion_type}) [{index+1}/{total_files}]")
        
        try:
            success, message = self.process_single_file(video_file, self.output_dir, conversion_type, voice_params)
            return success, message
        except Exception as e:
            error_msg = f"处理文件时发生错误: {str(e)}"
            return False, error_msg

    def process_single_file(self, video_file, output_dir, conversion_type, voice_params):
        """处理单个文件，支持单独配置"""
        # 保存当前处理的文件路径，用于进度追踪
        self._current_video_file = video_file
        
        try:
            if not self.is_running:
                return False, "处理已停止"
            
            file_name = os.path.basename(video_file)
            print(f"开始处理文件: {video_file}")
            print(f"转换类型: {conversion_type}")
            print(f"语音参数: {voice_params}")
            
            # 创建文件专用的输出目录
            base_name = os.path.splitext(os.path.basename(video_file))[0]
            file_output_dir = os.path.join(output_dir, base_name)
            os.makedirs(file_output_dir, exist_ok=True)
            
            # 1. 提取音频 (5%)
            self.step_progress.emit("步骤 1/6", f"正在提取音频: {file_name}")
            self._emit_progress(5, video_file)
            import generateWav
            
            # 生成带有文件名的音频文件名
            import re
            clean_name = re.sub(r'[^\w\-_]', '_', base_name)
            audio_filename = f'{clean_name}_extractedAudio.wav'
            
            wav_path = generateWav.run(video_file, file_output_dir, audio_filename)
            if not wav_path or not os.path.exists(wav_path):
                return False, "音频提取失败 - 请检查视频文件是否包含音频轨道"
            
            self._emit_progress(10, video_file)  # 音频提取完成
            
            # 2. 语音识别 (或使用外部字幕)
            
            # 检查是否有手动关联的外部字幕
            normalized_video_path = os.path.normpath(os.path.abspath(video_file)).replace('\\', '/')
            external_subtitle = self.manual_subtitles.get(normalized_video_path)
            
            subtitle_filename = f'{clean_name}_subtitle.srt'
            subtitle_file = os.path.join(file_output_dir, subtitle_filename)
            
            if external_subtitle and os.path.exists(external_subtitle):
                self.step_progress.emit("步骤 2/6", f"正在加载外部字幕: {os.path.basename(external_subtitle)}")
                print(f"使用外部字幕: {external_subtitle}")
                
                try:
                    import shutil
                    shutil.copy2(external_subtitle, subtitle_file)
                    print(f"外部字幕已复制到: {subtitle_file}")
                except Exception as e:
                    print(f"复制外部字幕失败: {e}")
                    # 如果复制失败，回退到语音识别
                    self.step_progress.emit("步骤 2/6", f"加载外部字幕失败，开始语音识别...")
                    import video_to_txt
                    subtitle_file = video_to_txt.run(wav_path, file_output_dir, subtitle_filename)
            else:
                self.step_progress.emit("步骤 2/6", f"正在识别语音，需要较长时间...")
                self._emit_progress(15, video_file)
                import video_to_txt
                subtitle_file = video_to_txt.run(wav_path, file_output_dir, subtitle_filename)
            
            if not subtitle_file or not os.path.exists(subtitle_file):
                return False, "语音识别失败 - 请检查API配置或音频质量"
            
            self._emit_progress(35, video_file)  # 语音识别完成
            
            # 读取并发送原始字幕
            try:
                with open(subtitle_file, 'r', encoding='utf-8') as f:
                    subtitle_content = f.read()
                self.subtitle_generated.emit(video_file, "original", subtitle_content)
                print(f"已发送原始字幕: {len(subtitle_content)} 字符")
                
                # ======= 审核暂停逻辑 =======
                # 创建该文件的审核事件
                import threading
                review_event = threading.Event()
                self.review_events[video_file] = review_event
                self.files_waiting_review[video_file] = True
                
                # 发送审核请求信号
                self.review_requested.emit(video_file, subtitle_file, subtitle_content)
                self.step_progress.emit("⏸️ 等待审核", f"请检查字幕后点击确认: {file_name}")
                print(f"⏸️ 等待用户审核字幕: {file_name}")
                
                # 阻塞等待用户确认（不影响其他线程）
                while self.files_waiting_review.get(video_file, False) and self.is_running:
                    review_event.wait(timeout=0.2)  # 非阻塞式等待，200ms轮询
                    review_event.clear()  # 清除事件以便下次等待
                
                if not self.is_running:
                    return False, "处理已停止"
                
                # 检查是否有编辑后的内容
                if video_file in self.files_review_content:
                    edited_content = self.files_review_content.pop(video_file)
                    # 将编辑后的内容写回字幕文件
                    with open(subtitle_file, 'w', encoding='utf-8') as f:
                        f.write(edited_content)
                    subtitle_content = edited_content
                    print(f"✅ 已应用用户编辑的字幕: {file_name}")
                else:
                    print(f"▶️ 字幕审核完成，继续处理: {file_name}")
                
                # 清理审核状态
                self.review_events.pop(video_file, None)
                # ======= 审核暂停逻辑结束 =======
                
            except Exception as e:
                print(f"读取字幕文件失败: {e}")
            
            # 3. 语音合成（包含智能转换和翻译处理）
            self.step_progress.emit("步骤 3/6", f"正在分析语言并进行语音合成: {conversion_type}")
            self._emit_progress(40, video_file)
            actual_conversion_type = conversion_type
            if conversion_type == "智能转换":
                # 检测语言
                with open(subtitle_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                detected_lang = self.detectLanguage(content)
                
                if detected_lang == "chinese":
                    actual_conversion_type = "中文转英文"
                elif detected_lang == "english":
                    actual_conversion_type = "英文转中文"
                else:
                    actual_conversion_type = "英文转中文"  # 默认
                
                # 根据实际转换类型选择正确的发音人
                if voice_params.get('voice_type') == "auto_detect":
                    if actual_conversion_type in ["中文转英文", "英文转英文"]:
                        # 目标语言是英文，使用英文发音人
                        voice_type = voice_params.get('voice_type_en', 'x4_EnUs_Laura_education')
                    else:
                        # 目标语言是中文，使用中文发音人
                        voice_type = voice_params.get('voice_type_cn', 'xiaoyan')
                    
                    # 更新voice_params中的voice_type
                    voice_params['voice_type'] = voice_type
                    print(f"🧠 智能转换：检测到 {detected_lang} -> {actual_conversion_type}，选择发音人：{voice_type}")
                
                self.step_progress.emit("步骤 3/6", f"智能检测为: {detected_lang} -> {actual_conversion_type}，发音人：{voice_params.get('voice_type', 'xiaoyan')}")
            
            # 语音合成
            type_map = {
                "智能转换": "smart",
                "中文转英文": "cn_to_en", 
                "中文转中文": "cn_to_cn", 
                "英文转中文": "en_to_cn", 
                "英文转英文": "en_to_en"
            }
            conversion_suffix = type_map.get(actual_conversion_type, 'new')
            
            # 修复：确保输出文件有正确的扩展名
            original_filename = os.path.basename(video_file)
            original_name, original_ext = os.path.splitext(original_filename)
            if not original_ext:
                original_ext = '.mp4'  # 默认使用mp4格式
            final_video_path = os.path.join(file_output_dir, f"{original_name}_{conversion_suffix}{original_ext}")
            
            print(f"📁 输出文件路径: {final_video_path}")
            
            # 获取语音参数
            voice_type = voice_params.get('voice_type', 'xiaoyan')
            speed = voice_params.get('speed', 100)
            volume = voice_params.get('volume', 80)
            
            print(f"使用语音参数: 发音人={voice_type}, 语速={speed}%, 音量={volume}%")
            
            # 路径一致性检查
            print(f"📁 路径检查:")
            print(f"   视频文件: {video_file}")
            print(f"   输出目录: {file_output_dir}")
            print(f"   音频文件: {wav_path}")
            print(f"   字幕文件: {subtitle_file}")
            print(f"   最终视频: {final_video_path}")
            print(f"   所有路径存在性检查: 音频={os.path.exists(wav_path)}, 字幕={os.path.exists(subtitle_file)}")
            
            # 使用统一语音合成模块
            generated_video_path = None
            try:
                from unified_speech_synthesis import UnifiedSpeechSynthesis
                
                synthesis = UnifiedSpeechSynthesis()
                
                def progress_callback(progress, message):
                    self.step_progress.emit("步骤 4/6", f"{message} ({progress}%)")
                
                print(f"🔧 调用unified_speech_synthesis.process_video:")
                print(f"   video_file: {video_file}")
                print(f"   subtitle_file: {subtitle_file}")
                print(f"   output_path: {final_video_path}")
                print(f"   existing_audio_path: {wav_path}")
                
                generated_video_path = synthesis.process_video(
                    video_file=video_file,
                    subtitle_file=subtitle_file,
                    output_path=final_video_path,
                    conversion_type=actual_conversion_type,
                    voice_type=voice_type,
                    speed=speed,
                    volume=volume,
                    progress_callback=progress_callback,
                    existing_audio_path=wav_path  # 传递已提取的音频路径，避免重复提取
                )
                
                # 如果需要翻译，尝试获取转换后字幕
                if generated_video_path and actual_conversion_type in ["中文转英文", "英文转中文"]:
                    # 查找unified_speech_synthesis可能生成的转换后字幕文件
                    base_name = os.path.splitext(os.path.basename(subtitle_file))[0]
                    possible_translated_files = [
                        os.path.join(os.path.dirname(subtitle_file), f"{base_name}_translated.srt"),
                        os.path.join(file_output_dir, f"{clean_name}_translated.srt"),
                        os.path.join(file_output_dir, "translated.srt")
                    ]
                    
                    translated_found = False
                    for translated_file in possible_translated_files:
                        if os.path.exists(translated_file):
                            try:
                                with open(translated_file, 'r', encoding='utf-8') as f:
                                    translated_content = f.read()
                                self.subtitle_generated.emit(video_file, "converted", translated_content)
                                print(f"✅ 找到并发送转换后字幕: {translated_file}")
                                translated_found = True
                                break
                            except Exception as e:
                                print(f"读取转换后字幕失败: {e}")
                    
                    # 如果没有找到，手动生成转换后字幕作为备用
                    if not translated_found:
                        try:
                            self.step_progress.emit("步骤 4/6", "生成转换后字幕...")
                            translated_content = self._translate_subtitle_content(
                                subtitle_content, actual_conversion_type
                            )
                            self.subtitle_generated.emit(video_file, "converted", translated_content)
                            print(f"✅ 手动生成并发送转换后字幕")
                        except Exception as e:
                            print(f"手动生成转换后字幕失败: {e}")
                
            except Exception as e:
                error_msg = f"语音合成失败: {str(e)}"
                self.step_progress.emit("错误", error_msg)
                
                # 即使处理失败，也尝试发送转换后字幕
                if actual_conversion_type in ["中文转英文", "英文转中文"]:
                    try:
                        self.step_progress.emit("步骤 4/6", "处理失败但尝试生成转换后字幕...")
                        translated_content = self._translate_subtitle_content(
                            subtitle_content, actual_conversion_type
                        )
                        self.subtitle_generated.emit(video_file, "converted", translated_content)
                        print(f"✅ 处理失败但成功生成并发送转换后字幕")
                    except Exception as translate_error:
                        print(f"生成转换后字幕也失败: {translate_error}")
                
                return False, error_msg
            
            # 4. 字幕嵌入处理
            if generated_video_path and os.path.exists(generated_video_path):
                self.step_progress.emit("步骤 5/6", "正在嵌入字幕到视频...")
                self._emit_progress(75, video_file)
                
                # 检查是否需要嵌入字幕
                subtitle_mode = voice_params.get('subtitle_mode', '不嵌入字幕')
                generate_bilingual = voice_params.get('generate_bilingual', False)
                
                if subtitle_mode != '不嵌入字幕':
                    try:
                        import addSrt
                        
                        # 准备字幕文件路径
                        original_subtitle = subtitle_file
                        final_output_path = generated_video_path
                        
                        # 检查是否需要双语字幕
                        if generate_bilingual and actual_conversion_type in ["中文转英文", "英文转中文"]:
                            self.step_progress.emit("步骤 6/6", "正在生成双语字幕...")
                            self._emit_progress(85, video_file)
                            
                            # 创建双语字幕文件
                            bilingual_subtitle_path = self._create_bilingual_subtitle(
                                original_subtitle, 
                                subtitle_content, 
                                actual_conversion_type,
                                file_output_dir,
                                clean_name
                            )
                            
                            if bilingual_subtitle_path:
                                # 使用双语字幕嵌入
                                subtitled_video_path = os.path.join(
                                    file_output_dir, 
                                    f"{clean_name}_{conversion_suffix}_with_bilingual_subtitles{original_ext}"
                                )
                                
                                if subtitle_mode == "硬字幕（烧录到视频）":
                                    success = addSrt.run(
                                        generated_video_path, 
                                        bilingual_subtitle_path, 
                                        subtitled_video_path, 
                                        hard_subtitle=True,
                                        style_options=voice_params.get('subtitle_style')
                                    )
                                else:
                                    success = addSrt.run(
                                        generated_video_path, 
                                        bilingual_subtitle_path, 
                                        subtitled_video_path, 
                                        hard_subtitle=False,
                                        style_options=self.voice_params.get('subtitle_style') if hasattr(self, 'voice_params') and self.voice_params else None
                                    )
                                
                                if success and os.path.exists(subtitled_video_path):
                                    final_output_path = subtitled_video_path
                                    print(f"✅ 双语字幕嵌入成功: {subtitled_video_path}")
                                else:
                                    print(f"❌ 双语字幕嵌入失败，使用原视频")
                            else:
                                print(f"❌ 双语字幕创建失败")
                        
                        else:
                            # 单语字幕嵌入
                            self.step_progress.emit("步骤 6/6", "正在嵌入单语字幕...")
                            
                            # 选择要嵌入的字幕（优先使用转换后字幕）
                            subtitle_to_embed = original_subtitle
                            if actual_conversion_type in ["中文转英文", "英文转中文"]:
                                # 尝试找到转换后字幕
                                possible_translated_files = [
                                    os.path.join(file_output_dir, f"{clean_name}_translated.srt"),
                                    os.path.join(os.path.dirname(subtitle_file), f"{os.path.splitext(os.path.basename(subtitle_file))[0]}_translated.srt")
                                ]
                                
                                for translated_file in possible_translated_files:
                                    if os.path.exists(translated_file):
                                        subtitle_to_embed = translated_file
                                        break
                            
                            subtitled_video_path = os.path.join(
                                file_output_dir, 
                                f"{clean_name}_{conversion_suffix}_with_subtitles{original_ext}"
                            )
                            
                            if subtitle_mode == "硬字幕（烧录到视频）":
                                success = addSrt.run(
                                    generated_video_path, 
                                    subtitle_to_embed, 
                                    subtitled_video_path, 
                                    hard_subtitle=True,
                                    style_options=voice_params.get('subtitle_style')
                                )
                            else:
                                success = addSrt.run(
                                    generated_video_path, 
                                    subtitle_to_embed, 
                                    subtitled_video_path, 
                                    hard_subtitle=False,
                                    style_options=voice_params.get('subtitle_style')
                                )
                            
                            if success and os.path.exists(subtitled_video_path):
                                final_output_path = subtitled_video_path
                                print(f"✅ 字幕嵌入成功: {subtitled_video_path}")
                            else:
                                print(f"❌ 字幕嵌入失败，使用原视频")
                        
                        # 更新最终输出路径
                        generated_video_path = final_output_path
                        
                    except Exception as e:
                        print(f"字幕嵌入过程中发生错误: {str(e)}")
                        self.step_progress.emit("警告", f"字幕嵌入失败: {str(e)}")
                
                else:
                    print("用户选择不嵌入字幕，跳过字幕嵌入步骤")
            
            # 验证输出文件
            final_output = generated_video_path if generated_video_path and os.path.exists(generated_video_path) else final_video_path
            
            if os.path.exists(final_output):
                file_size = os.path.getsize(final_output) / (1024 * 1024)
                success_msg = f"处理成功 ({actual_conversion_type}) - {file_size:.1f}MB"
                print(f"✅ {success_msg}: {final_output}")
                self._emit_progress(100, video_file)  # 文件处理完成
                return True, success_msg
            else:
                return False, f"输出文件未生成: {final_output}"
                
        except Exception as e:
            error_msg = f"处理失败: {str(e)}"
            print(f"❌ {error_msg}")
            import traceback
            traceback.print_exc()
            return False, error_msg

    def embedSubtitles(self, video_file, subtitle_file):
        """嵌入字幕到视频（简化版）"""
        # 这个方法保持原样，用于向后兼容
        return True
    
    def stop_processing(self):
        """停止处理"""
        self.is_running = False
        # 唤醒所有等待审核的事件，让它们可以检查is_running并退出
        for event in self.review_events.values():
            event.set()
    
    def continue_file_review(self, file_path, edited_content=None):
        """用户确认某个文件的字幕审核后继续处理
        
        Args:
            file_path: 视频文件路径
            edited_content: 用户编辑后的字幕内容（可选）
        """
        print(f"▶️ 用户确认字幕审核: {os.path.basename(file_path)}")
        
        # 保存编辑后的内容
        if edited_content:
            self.files_review_content[file_path] = edited_content
        
        # 标记该文件审核完成
        self.files_waiting_review[file_path] = False
        
        # 唤醒等待的事件
        if file_path in self.review_events:
            self.review_events[file_path].set()

    def _check_pause_state(self):
        """检查暂停状态"""
        while self.is_paused and self.is_running:
            self.msleep(100)
    
    def _translate_subtitle_content(self, subtitle_content, conversion_type):
        """翻译字幕内容"""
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
            elif conversion_type == "英文转中文":
                from_lang = 'en' 
                to_lang = 'zh'
            else:
                return subtitle_content  # 不需要翻译
            
            translated_lines = []
            
            for i, (index, start_time, end_time, text) in enumerate(matches):
                # 清理文本
                clean_text = text.strip().replace('\n', ' ')
                
                if clean_text:
                    # 翻译文本
                    try:
                        translated_text = translate(clean_text, from_lang, to_lang)
                        if not translated_text:
                            translated_text = clean_text  # 翻译失败时保留原文
                    except Exception as e:
                        print(f"翻译第{i+1}行失败: {e}")
                        translated_text = clean_text
                else:
                    translated_text = clean_text
                
                # 重构字幕条目 - 使用连续序号 (i+1) 而非原始序号
                translated_entry = f"{i+1}\n{start_time} --> {end_time}\n{translated_text}\n"
                translated_lines.append(translated_entry)
            
            return '\n'.join(translated_lines)
            
        except Exception as e:
            print(f"翻译字幕内容失败: {e}")
            return subtitle_content  # 出错时返回原内容

    def _create_bilingual_subtitle(self, original_subtitle_path, original_content, conversion_type, output_dir, clean_name):
        """创建双语字幕文件"""
        try:
            import re
            
            print(f"开始创建双语字幕，转换类型: {conversion_type}")
            
            # 解析原始字幕
            subtitle_pattern = r'(\d+)\n(\d{2}:\d{2}:\d{2},\d{3}) --> (\d{2}:\d{2}:\d{2},\d{3})\n(.*?)(?=\n\d+\n|\n*$)'
            original_matches = re.findall(subtitle_pattern, original_content, re.DOTALL)
            
            if not original_matches:
                print("无法解析原始字幕格式")
                return None
            
            # 获取翻译后内容
            translated_content = self._translate_subtitle_content(original_content, conversion_type)
            translated_matches = re.findall(subtitle_pattern, translated_content, re.DOTALL)
            
            if len(original_matches) != len(translated_matches):
                print(f"字幕条目数量不匹配: 原始({len(original_matches)}) vs 翻译({len(translated_matches)})")
                # 当数量不匹配时，以较少的为准
                min_length = min(len(original_matches), len(translated_matches))
                original_matches = original_matches[:min_length]
                translated_matches = translated_matches[:min_length]
            
            # 创建双语字幕
            bilingual_entries = []
            
            for idx, (orig_match, trans_match) in enumerate(zip(original_matches, translated_matches), start=1):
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
                    
                # 构建双语SRT条目 - 使用连续序号
                entry = f"{idx}\n{orig_start} --> {orig_end}\n{bilingual_text}\n"
                bilingual_entries.append(entry)
            
            # 保存双语字幕文件
            bilingual_subtitle_path = os.path.join(output_dir, f"{clean_name}_bilingual.srt")
            
            with open(bilingual_subtitle_path, 'w', encoding='utf-8') as f:
                f.write("\n".join(bilingual_entries))
            
            print(f"✅ 双语字幕文件已创建: {bilingual_subtitle_path}")
            
            return bilingual_subtitle_path
            
        except Exception as e:
            print(f"创建双语字幕失败: {str(e)}")
            import traceback
            traceback.print_exc()
            return None

class BatchProcessDialog(QDialog):
    """批量处理对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.file_list = []
        self.output_dir = ""
        self.process_thread = None
        
        # 新增：文件配置字典，存储每个文件的单独配置
        self.file_configs = {}  # {file_path: {'conversion_type': str, 'voice_params': dict}}
        
        self.manual_subtitles = {}  # {normalized_video_path: subtitle_path}

        self.voice_preview_workers = []
        if QT_MULTIMEDIA_AVAILABLE:
            self.voice_preview_effect = QSoundEffect()
            self.voice_preview_effect.setVolume(0.9)
        else:
            self.voice_preview_effect = None

        # ============ 优化1&2: 进度跟踪相关属性 ============
        self.failed_files = []  # 记录失败的文件信息 [{file, reason, step}]
        self.start_time = None  # 批处理开始时间
        self.completed_count = 0  # 已完成文件数量
        
        # ============ 优化7: 心跳动画 ============
        self.heartbeat_worker = None  # 心跳线程
        
        # ============ 字幕审核状态追踪 ============
        self.pending_review_files = {}  # {file_path: {'subtitle_file': str, 'content': str}}

        self.setupUi()
        
    def setupUi(self):
        self.setWindowTitle("批量视频处理")
        self.setModal(True)
        # 【新增】添加最大化按钮到标题栏
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        # 【修复】减小窗口高度，防止超出屏幕
        self.resize(1000, 700)  # 调整窗口大小，确保在标准屏幕上完整显示
        
        layout = QVBoxLayout(self)
        
        # 【优化】使用 QSplitter 替换固定的水平布局，实现灵活的左右分割
        main_content_splitter = QSplitter(Qt.Horizontal)
        main_content_splitter.setHandleWidth(8)
        main_content_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #e0e0e0;
                border-radius: 2px;
            }
            QSplitter::handle:hover {
                background-color: #c0c0c0;
            }
        """)
        
        # 左侧：文件列表区域
        left_panel_widget = QWidget()
        left_panel = QVBoxLayout(left_panel_widget)
        
        # 文件列表区域（顶部占比异常的根因：header占满空间的占位卡片）
        # 修复：移除额外占位卡片，确保第一块就是“文件列表”分组
        file_section = QGroupBox("文件列表")
        # 【优化】移除固定宽度和最大高度限制，让其更灵活地适应窗口大小
        file_section.setMinimumWidth(400)
        # 移除最大高度限制，让其根据内容自动调整
        file_layout = QVBoxLayout(file_section)
        file_layout.setSpacing(6)  # 进一步减小组件间距
        file_layout.setContentsMargins(8, 8, 8, 8)  # 减小边距
        
        # 文件操作按钮（进一步收紧高度）
        file_buttons_container = QWidget()
        file_buttons_container.setMinimumHeight(40)
        file_buttons_layout = QHBoxLayout(file_buttons_container)
        file_buttons_layout.setSpacing(8)
        file_buttons_layout.setContentsMargins(6, 6, 6, 6)
        
        self.add_files_btn = QPushButton("添加文件")
        self.add_files_btn.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        self.add_files_btn.clicked.connect(self.addFiles)
        # 【优化】移除固定尺寸，使用更灵活的最小尺寸
        self.add_files_btn.setMinimumHeight(30)
        self.add_files_btn.setMinimumWidth(60)
        
        self.add_folder_btn = QPushButton("添加文件夹")
        self.add_folder_btn.setIcon(self.style().standardIcon(QStyle.SP_DirIcon))
        self.add_folder_btn.clicked.connect(self.addFolder)
        # 【优化】移除固定尺寸
        self.add_folder_btn.setMinimumHeight(30)
        self.add_folder_btn.setMinimumWidth(70)
        
        self.remove_btn = QPushButton("移除选中")
        self.remove_btn.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        self.remove_btn.clicked.connect(self.removeSelected)
        # 【优化】移除固定尺寸
        self.remove_btn.setMinimumHeight(30)
        self.remove_btn.setMinimumWidth(60)
        
        self.clear_btn = QPushButton("清空列表")
        self.clear_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogResetButton))
        self.clear_btn.clicked.connect(self.clearList)
        # 【优化】移除固定尺寸
        self.clear_btn.setMinimumHeight(30)
        self.clear_btn.setMinimumWidth(60)

        
        # 创建工具下拉菜单按钮（合并字幕操作、配置查看、清缓存等功能）
        self.tools_menu_btn = QPushButton("工具")
        self.tools_menu_btn.setIcon(self.style().standardIcon(QStyle.SP_ComputerIcon))
        self.tools_menu_btn.setMinimumHeight(30)
        self.tools_menu_btn.setMinimumWidth(70)

        # 创建工具菜单
        self.tools_menu = QMenu(self.tools_menu_btn)
        self.tools_menu.addAction("关联字幕", self.attachExternalSubtitle)
        self.tools_menu.addAction("移除字幕", self.detachExternalSubtitle)
        self.tools_menu.addSeparator()
        self.tools_menu.addAction("查看配置", self.viewAllConfigurations)
        self.tools_menu.addAction("清空缓存", self.clearVoiceCache)
        self.tools_menu_btn.setMenu(self.tools_menu)
        
        # 添加显眼的关联字幕按钮
        self.set_subtitle_btn = QPushButton("关联字幕")
        self.set_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_FileDialogDetailedView))
        self.set_subtitle_btn.setMinimumHeight(30)
        self.set_subtitle_btn.setMinimumWidth(80)
        self.set_subtitle_btn.setToolTip("为选中的文件关联外部字幕，跳过语音识别")
        self.set_subtitle_btn.clicked.connect(self.attachExternalSubtitle)
        self.set_subtitle_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #28a745, stop:1 #218838);
                color: white;
                border: 2px solid #28a745;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #218838, stop:1 #1e7e34);
                border-color: #1e7e34;
            }
        """)

        file_buttons_layout.addWidget(self.add_files_btn)
        file_buttons_layout.addWidget(self.add_folder_btn)
        file_buttons_layout.addWidget(self.set_subtitle_btn)
        file_buttons_layout.addWidget(self.remove_btn)
        file_buttons_layout.addWidget(self.clear_btn)
        file_buttons_layout.addStretch()
        
        # 文件列表
        self.file_list_widget = QListWidget()
        self.file_list_widget.setSelectionMode(QAbstractItemView.ExtendedSelection)
        # 【优化】减小最小高度，移除最大高度限制，让列表更灵活
        self.file_list_widget.setMinimumHeight(100)
        # 不设置最大高度，让其根据内容和可用空间调整
        self.file_list_widget.itemSelectionChanged.connect(self.onFileSelectionChanged)
        
        # 文件数量显示
        self.file_count_label = QLabel("已添加 0 个文件")
        self.file_count_label.setStyleSheet("font-weight: bold; color: #0078D7; margin: 5px;")
        
        file_layout.addWidget(file_buttons_container)
        file_layout.addWidget(self.file_list_widget)
        file_layout.addWidget(self.file_count_label)
        
        left_panel.addWidget(file_section)
        
        # 进度和控制区域
        progress_section = QGroupBox("处理进度")
        progress_layout = QVBoxLayout(progress_section)
        progress_layout.setSpacing(10)
        
        # 总体进度条
        self.overall_progress = QProgressBar()
        self.overall_progress.setMinimum(0)
        self.overall_progress.setMaximum(100)
        self.overall_progress.setValue(0)
        self.overall_progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #ddd;
                border-radius: 6px;
                text-align: center;
                font-weight: bold;
                font-size: 11px;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #0078D7;
                border-radius: 5px;
            }
        """)
        
        # 当前文件进度条
        self.current_file_progress = QProgressBar()
        self.current_file_progress.setMinimum(0)
        self.current_file_progress.setMaximum(100)
        self.current_file_progress.setValue(0)
        self.current_file_progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #ddd;
                border-radius: 6px;
                text-align: center;
                font-weight: bold;
                font-size: 11px;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #28a745;
                border-radius: 5px;
            }
        """)
        
        # 进度标签
        self.overall_progress_label = QLabel("总体进度: 等待开始...")
        self.overall_progress_label.setStyleSheet("font-weight: bold; color: #333; font-size: 12px;")
        
        self.current_file_label = QLabel("当前文件: 未开始")
        self.current_file_label.setStyleSheet("font-weight: bold; color: #666; font-size: 11px;")
        
        # 处理状态显示
        self.status_label = QLabel("状态: 等待开始处理...")
        self.status_label.setStyleSheet("""
            QLabel {
                font-size: 12px;
                color: #333;
                padding: 8px;
                background-color: #f8f9fa;
                border: 1px solid #e9ecef;
                border-radius: 4px;
            }
        """)
        
        progress_layout.addWidget(self.overall_progress_label)
        progress_layout.addWidget(self.overall_progress)
        progress_layout.addWidget(self.current_file_label)
        progress_layout.addWidget(self.current_file_progress)
        progress_layout.addWidget(self.status_label)
        
        # ============ 优化1: 详细进度标签 ============
        self.detailed_progress_label = QLabel("等待开始...")
        self.detailed_progress_label.setStyleSheet("""
            QLabel {
                font-size: 11px;
                color: #666;
                padding: 5px;
                font-family: 'Consolas', monospace;
                background-color: #fafafa;
                border: 1px solid #e9ecef;
                border-radius: 3px;
            }
        """)
        progress_layout.addWidget(self.detailed_progress_label)
        
        # ============ 优化2: 剩余时间显示 ============
        self.remaining_time_label = QLabel("")
        self.remaining_time_label.setStyleSheet("""
            QLabel {
                font-size: 11px;
                color: #0078D7;
                padding: 3px;
                font-weight: bold;
            }
        """)
        progress_layout.addWidget(self.remaining_time_label)
        
        # 控制按钮
        control_layout = QHBoxLayout()
        control_layout.setSpacing(15)
        
        self.start_btn = QPushButton("开始批量处理")
        self.start_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        # 使用统一QSS，不用内联样式，并控制尺寸
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.setMinimumHeight(32)
        self.start_btn.setMinimumWidth(110)
        self.start_btn.clicked.connect(self.startBatchProcessing)
        
        self.stop_btn = QPushButton("停止处理")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
        # 使用统一QSS，不用内联样式，并控制尺寸
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setMinimumHeight(32)
        self.stop_btn.setMinimumWidth(96)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stopBatchProcessing)
        
        control_layout.addWidget(self.start_btn)
        control_layout.addWidget(self.stop_btn)
        control_layout.addStretch()  # 弹性空间
        
        progress_layout.addLayout(control_layout)
        
        left_panel.addWidget(progress_section)
        
        # 输出目录选择
        output_group = QGroupBox("输出设置")
        output_layout = QVBoxLayout(output_group)
        output_layout.setSpacing(8)
        
        output_dir_layout = QHBoxLayout()
        output_dir_layout.setSpacing(10)
        
        self.output_path_label = QLabel("未选择输出目录")
        self.output_path_label.setStyleSheet("""
            QLabel {
                padding: 8px;
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: #f8f9fa;
                font-size: 11px;
                color: #666;
            }
        """)
        
        self.output_dir_btn = QPushButton("选择输出目录")
        self.output_dir_btn.setIcon(self.style().standardIcon(QStyle.SP_DirOpenIcon))
        # 【优化】减小按钮高度
        self.output_dir_btn.setMinimumHeight(30)
        self.output_dir_btn.clicked.connect(self.selectOutputDir)
        
        output_dir_layout.addWidget(self.output_path_label, 1)
        output_dir_layout.addWidget(self.output_dir_btn, 0)
        
        output_layout.addLayout(output_dir_layout)
        
        left_panel.addWidget(output_group)
        
        # 日志显示区域
        log_group = QGroupBox("处理日志")
        log_layout = QVBoxLayout(log_group)
        log_layout.setSpacing(5)
        
        self.log_text = QTextEdit()
        # 【优化】移除固定高度限制，交由布局与分割器控制
        sizePolicy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.log_text.setSizePolicy(sizePolicy)
        self.log_text.setMinimumHeight(80)
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 6px;
                background-color: #fafafa;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 10px;
                padding: 5px;
            }
        """)
        
        # 日志控制按钮
        log_control_layout = QHBoxLayout()
        
        clear_log_btn = QPushButton("清空日志")
        clear_log_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogResetButton))
        clear_log_btn.setMaximumWidth(80)
        clear_log_btn.clicked.connect(lambda: self.log_text.clear())
        
        log_control_layout.addStretch()
        log_control_layout.addWidget(clear_log_btn)
        
        log_layout.addWidget(self.log_text)
        log_layout.addLayout(log_control_layout)
        
        left_panel.addWidget(log_group)
        
        # 右侧区域：配置面板（加入预览按钮）
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        
        # 配置模式选择 - 左对齐
        config_mode_group = QGroupBox("配置模式")
        config_mode_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        config_mode_layout = QVBoxLayout(config_mode_group)
        config_mode_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)  # 左对齐
        config_mode_layout.setContentsMargins(12, 12, 12, 12)
        config_mode_layout.setSpacing(8)
        # 对齐右侧整体内容：与下方 config_container 左边缘对齐
        right_layout.setContentsMargins(6, 6, 6, 6)
        
        self.global_config_radio = QRadioButton("统一配置（所有文件使用相同设置）")
        self.global_config_radio.setStyleSheet("QRadioButton { text-align: left; }")  # 文字左对齐
        self.individual_config_radio = QRadioButton("单独配置（每个文件使用不同设置）")
        self.individual_config_radio.setStyleSheet("QRadioButton { text-align: left; }")  # 文字左对齐
        self.global_config_radio.setChecked(True)  # 默认统一配置
        
        # 配置模式改变时的处理
        self.global_config_radio.toggled.connect(self.onConfigModeChanged)
        self.individual_config_radio.toggled.connect(self.onConfigModeChanged)
        
        config_mode_layout.addWidget(self.global_config_radio, 0, Qt.AlignLeft)
        config_mode_layout.addWidget(self.individual_config_radio, 0, Qt.AlignLeft)
        
        # 配置面板容器
        self.config_container = QWidget()
        config_container_layout = QVBoxLayout(self.config_container)
        config_container_layout.setContentsMargins(0, 0, 0, 0)
        config_container_layout.setSpacing(12)
        # 确保右侧容器整体左上对齐
        config_container_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        config_container_layout.addWidget(config_mode_group)
        
        # 文件选择提示（仅在单独配置模式下显示）
        self.file_selection_label = QLabel("请在左侧选择一个文件以配置其参数")
        self.file_selection_label.setAlignment(Qt.AlignCenter)
        self.file_selection_label.setStyleSheet("""
            QLabel {
                color: #666;
                font-style: italic;
                padding: 20px;
                border: 2px dashed #ccc;
                border-radius: 8px;
                background-color: #f9f9f9;
            }
        """)
        self.file_selection_label.setVisible(False)
        
        # 当前配置的文件名显示（仅在单独配置模式下显示）
        self.current_config_file_label = QLabel()
        self.current_config_file_label.setStyleSheet("""
            QLabel {
                font-weight: bold;
                color: #0078D7;
                padding: 8px;
                background-color: #e7f3ff;
                border-radius: 4px;
                border: 1px solid #0078D7;
            }
        """)
        self.current_config_file_label.setVisible(False)
        
        # 转换配置区域 - 左对齐
        conversion_group = QGroupBox("转换设置")
        conversion_layout = QGridLayout(conversion_group)
        conversion_layout.setSpacing(15)  # 增加间距
        conversion_layout.setVerticalSpacing(12)  # 增加垂直间距
        conversion_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)  # 左对齐
        
        # 转换类型
        conversion_type_label = QLabel("转换类型:")
        conversion_type_label.setStyleSheet("font-weight: bold; color: #333;")
        conversion_type_label.setAlignment(Qt.AlignLeft)  # 标签左对齐
        self.conversion_combo = QComboBox()
        self.conversion_combo.addItems([
            "智能转换", "中文转英文", "中文转中文", "英文转中文", "英文转英文"
        ])
        self.conversion_combo.currentTextChanged.connect(self.onConfigChanged)
        
        # 中文发音人
        voice_cn_label = QLabel("中文发音人:")
        voice_cn_label.setStyleSheet("font-weight: bold; color: #333;")
        voice_cn_label.setAlignment(Qt.AlignLeft)
        self.voice_combo_cn = QComboBox()
        voice_cn_items = [
            "xiaoyan (女声·亲和)",
            "aisjiuxu (男声·专业)",
            "aisxping (男声·成熟)",
            "aisjinger (女声·温暖)",
            "aisbabyxu (童声·可爱)"
        ]
        self.voice_combo_cn.addItems(voice_cn_items)
        self.voice_combo_cn.currentTextChanged.connect(self.onConfigChanged)

        self.voice_preview_cn_btn = QToolButton()
        self.voice_preview_cn_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.voice_preview_cn_btn.setIconSize(QSize(16, 16))
        self.voice_preview_cn_btn.setToolTip("试听当前中文发音人")
        self.voice_preview_cn_btn.setAutoRaise(True)
        self.voice_preview_cn_btn.setFixedSize(24, 24)
        self.voice_preview_cn_btn.clicked.connect(lambda: self.previewVoice('cn'))

        voice_cn_row = QHBoxLayout()
        voice_cn_row.setContentsMargins(0, 0, 0, 0)
        voice_cn_row.setSpacing(6)
        voice_cn_row.addWidget(self.voice_combo_cn)
        voice_cn_row.addWidget(self.voice_preview_cn_btn)
        voice_cn_row.addStretch()
        
        # 英文发音人
        voice_en_label = QLabel("英文发音人:")
        voice_en_label.setStyleSheet("font-weight: bold; color: #333;")
        voice_en_label.setAlignment(Qt.AlignLeft)
        self.voice_combo_en = QComboBox()
        voice_en_items = [
            "x4_EnUs_Laura_education (女声·教育)",
            "x4_EnUs_Alex_education (男声·教育)",
            "x4_EnUs_Emma_formal (女声·正式)",
            "x4_EnUs_Chris_formal (男声·正式)"
        ]
        self.voice_combo_en.addItems(voice_en_items)
        self.voice_combo_en.currentTextChanged.connect(self.onConfigChanged)

        self.voice_preview_en_btn = QToolButton()
        self.voice_preview_en_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.voice_preview_en_btn.setIconSize(QSize(16, 16))
        self.voice_preview_en_btn.setToolTip("试听当前英文发音人")
        self.voice_preview_en_btn.setAutoRaise(True)
        self.voice_preview_en_btn.setFixedSize(24, 24)
        self.voice_preview_en_btn.clicked.connect(lambda: self.previewVoice('en'))

        voice_en_row = QHBoxLayout()
        voice_en_row.setContentsMargins(0, 0, 0, 0)
        voice_en_row.setSpacing(6)
        voice_en_row.addWidget(self.voice_combo_en)
        voice_en_row.addWidget(self.voice_preview_en_btn)
        voice_en_row.addStretch()
        
        # 并发数量
        concurrent_label = QLabel("并发数量:")
        concurrent_label.setStyleSheet("font-weight: bold; color: #333;")
        concurrent_label.setAlignment(Qt.AlignLeft)
        self.concurrent_combo = QComboBox()
        self.concurrent_combo.addItems([
            "1个文件 (单线程，稳定，推荐)",
            "2个文件 (双线程，平衡)",
            "3个文件 (多线程，较快)",
            "4个文件 (最大并发，最快)"
        ])
        self.concurrent_combo.setCurrentIndex(0)  # 默认单线程
        self.concurrent_combo.setToolTip("同时处理的文件数量。单个文件内部总是串行处理确保稳定性，此设置只影响多个文件之间的并行度")
        self.concurrent_combo.currentIndexChanged.connect(self.onConfigChanged)
        
        conversion_layout.addWidget(conversion_type_label, 0, 0, Qt.AlignLeft)
        conversion_layout.addWidget(self.conversion_combo, 0, 1, Qt.AlignLeft)
        conversion_layout.addWidget(voice_cn_label, 1, 0, Qt.AlignLeft)
        conversion_layout.addLayout(voice_cn_row, 1, 1)
        conversion_layout.addWidget(voice_en_label, 2, 0, Qt.AlignLeft)
        conversion_layout.addLayout(voice_en_row, 2, 1)
        conversion_layout.addWidget(concurrent_label, 3, 0, Qt.AlignLeft)
        conversion_layout.addWidget(self.concurrent_combo, 3, 1, Qt.AlignLeft)
        
        # 语音参数区域 - 左对齐
        voice_params_group = QGroupBox("语音参数")
        voice_params_layout = QGridLayout(voice_params_group)
        voice_params_layout.setSpacing(15)  # 增加间距
        voice_params_layout.setVerticalSpacing(12)  # 增加垂直间距
        voice_params_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)  # 左对齐
        
        # 语速
        speed_label = QLabel("语速:")
        speed_label.setStyleSheet("font-weight: bold; color: #333;")
        speed_label.setAlignment(Qt.AlignLeft)  # 标签左对齐
        self.speed_slider = EnhancedSlider(50, 200, 100, 5, "%")
        self.speed_slider.valueChanged.connect(self.onConfigChanged)
        
        # 音量
        volume_label = QLabel("音量:")
        volume_label.setStyleSheet("font-weight: bold; color: #333;")
        volume_label.setAlignment(Qt.AlignLeft)  # 标签左对齐
        self.volume_slider = EnhancedSlider(0, 100, 80, 5, "%")
        self.volume_slider.valueChanged.connect(self.onConfigChanged)
        
        # 质量
        quality_label = QLabel("输出质量:")
        quality_label.setStyleSheet("font-weight: bold; color: #333;")
        quality_label.setAlignment(Qt.AlignLeft)  # 标签左对齐
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(["标准质量", "高质量", "超清质量"])
        self.quality_combo.setCurrentIndex(1)  # 默认高质量
        self.quality_combo.currentTextChanged.connect(self.onConfigChanged)
        
        voice_params_layout.addWidget(speed_label, 0, 0, Qt.AlignLeft)
        voice_params_layout.addWidget(self.speed_slider, 0, 1, Qt.AlignLeft)
        voice_params_layout.addWidget(volume_label, 1, 0, Qt.AlignLeft)
        voice_params_layout.addWidget(self.volume_slider, 1, 1, Qt.AlignLeft)
        voice_params_layout.addWidget(quality_label, 2, 0, Qt.AlignLeft)
        voice_params_layout.addWidget(self.quality_combo, 2, 1, Qt.AlignLeft)

        # 字幕设置
        subtitle_settings_group = QGroupBox("字幕设置")
        subtitle_settings_layout = QVBoxLayout(subtitle_settings_group)
        subtitle_settings_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        subtitle_settings_layout.setContentsMargins(15, 15, 15, 15)
        subtitle_settings_layout.setSpacing(15)  # 增加间距

        subtitle_header_layout = QGridLayout()
        subtitle_header_layout.setContentsMargins(0, 0, 0, 0)
        subtitle_header_layout.setHorizontalSpacing(12)
        subtitle_header_layout.setVerticalSpacing(8)
        subtitle_header_layout.setColumnStretch(1, 1)
        subtitle_header_layout.setColumnStretch(3, 1)

        subtitle_mode_label = QLabel("字幕嵌入:")
        subtitle_mode_label.setStyleSheet("font-weight: bold; color: #333;")
        subtitle_mode_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.subtitle_mode_combo = QComboBox()
        self.subtitle_mode_combo.addItems(["不嵌入字幕", "软字幕（生成字幕文件）", "硬字幕（烧录到视频）"])
        self.subtitle_mode_combo.setCurrentIndex(0)
        self.subtitle_mode_combo.setToolTip(
            "选择字幕嵌入方式。\n"
            "• 不嵌入字幕：仅生成字幕文件。\n"
            "• 软字幕：生成字幕文件，可在播放器中选择显示。\n"
            "• 硬字幕：字幕将烧录进视频，无法关闭。"
        )
        self.subtitle_mode_combo.currentTextChanged.connect(self.onConfigChanged)

        bilingual_label = QLabel("双语字幕:")
        bilingual_label.setStyleSheet("font-weight: bold; color: #333;")
        bilingual_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.bilingual_checkbox = QCheckBox("生成双语对照字幕")
        self.bilingual_checkbox.setToolTip("启用后会同时生成原文与译文字幕。")
        self.bilingual_checkbox.stateChanged.connect(self.onConfigChanged)

        subtitle_header_layout.addWidget(subtitle_mode_label, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        subtitle_header_layout.addWidget(self.subtitle_mode_combo, 0, 1, Qt.AlignLeft | Qt.AlignVCenter)
        
        # 移动双语字幕选项到第二行，并控制可见性
        self.bilingual_label = QLabel("双语字幕:")
        self.bilingual_label.setStyleSheet("font-weight: bold; color: #333;")
        self.bilingual_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        subtitle_header_layout.addWidget(self.bilingual_label, 1, 0, Qt.AlignLeft | Qt.AlignVCenter)
        
        self.bilingual_checkbox = QCheckBox("生成双语对照字幕")
        self.bilingual_checkbox.setToolTip("启用后会同时生成原文与译文字幕。")
        self.bilingual_checkbox.stateChanged.connect(self.onConfigChanged)
        self.bilingual_checkbox.stateChanged.connect(lambda: self.showSubtitlePreview())  # 更新预览
        subtitle_header_layout.addWidget(self.bilingual_checkbox, 1, 1, 1, 3, Qt.AlignLeft | Qt.AlignVCenter)

        subtitle_settings_layout.addLayout(subtitle_header_layout)

        self.subtitle_style_container = QWidget()
        style_layout = QGridLayout(self.subtitle_style_container)
        style_layout.setContentsMargins(0, 0, 0, 0)
        style_layout.setHorizontalSpacing(12)
        style_layout.setVerticalSpacing(8)
        style_layout.setColumnStretch(1, 1)
        style_layout.setColumnStretch(3, 1)

        font_label = QLabel("字体:")
        self.subtitle_font_combo = QFontComboBox()
        # 只显示可缩放字体，排除位图字体
        self.subtitle_font_combo.setFontFilters(QFontComboBox.ScalableFonts)
        # 设置默认字体为微软雅黑
        default_font = QFont("Microsoft YaHei")
        if QFontInfo(default_font).family() == "Microsoft YaHei":
            self.subtitle_font_combo.setCurrentFont(default_font)
        else:
            for fallback in ["SimHei", "SimSun", "Arial"]:
                fallback_font = QFont(fallback)
                if QFontInfo(fallback_font).family() == fallback:
                    self.subtitle_font_combo.setCurrentFont(fallback_font)
                    break

        size_label = QLabel("字号:")
        self.subtitle_font_size = QSpinBox()
        self.subtitle_font_size.setRange(8, 96)
        self.subtitle_font_size.setValue(20)

        font_color_label = QLabel("字体颜色:")
        self.subtitle_font_color_btn = self._createSubtitleColorSwatch("#FFFFFF")

        outline_color_label = QLabel("描边颜色:")
        self.subtitle_outline_color_btn = self._createSubtitleColorSwatch("#000000")

        outline_width_label = QLabel("描边宽度:")
        self.subtitle_outline_width = QSpinBox()
        self.subtitle_outline_width.setRange(0, 10)
        self.subtitle_outline_width.setValue(1)

        position_label = QLabel("位置:")
        subtitle_field_labels = [font_label, size_label, font_color_label, outline_color_label, outline_width_label, position_label]
        for lbl in subtitle_field_labels:
            lbl.setStyleSheet("font-weight: bold; color: #333;")
            lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.subtitle_position_combo = QComboBox()
        self.subtitle_position_combo.addItems(["底部居中", "顶部居中", "中部居中", "左下", "右下", "左上", "右上", "左中", "右中"])

        self.subtitle_font_combo.setMinimumWidth(180)
        self.subtitle_font_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.subtitle_font_size.setMaximumWidth(100)
        self.subtitle_outline_width.setMaximumWidth(100)
        self.subtitle_position_combo.setMinimumWidth(140)
        self.subtitle_position_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        style_layout.addWidget(font_label, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_font_combo, 0, 1, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(size_label, 0, 2, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_font_size, 0, 3, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(font_color_label, 1, 0, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_font_color_btn, 1, 1, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(outline_color_label, 1, 2, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_outline_color_btn, 1, 3, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(outline_width_label, 2, 0, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_outline_width, 2, 1, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(position_label, 2, 2, Qt.AlignLeft | Qt.AlignVCenter)
        style_layout.addWidget(self.subtitle_position_combo, 2, 3, Qt.AlignLeft | Qt.AlignVCenter)

        self.subtitle_preview_label = QLabel()
        self.subtitle_preview_label.setMinimumHeight(140)
        self.subtitle_preview_label.setAlignment(Qt.AlignCenter)
        self.subtitle_preview_label.setStyleSheet(
            "background-color: #202020; border: 1px solid #d0d0d0; border-radius: 6px; color: #ffffff;"
        )
        self.subtitle_preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        style_layout.addWidget(self.subtitle_preview_label, 3, 0, 1, 4)

        subtitle_settings_layout.addWidget(self.subtitle_style_container)
        subtitle_settings_layout.addStretch()

        def _toggle_subtitle_style():
            mode = self.subtitle_mode_combo.currentText()
            show_style = mode == "硬字幕（烧录到视频）"
            show_bilingual = mode in ["软字幕（生成字幕文件）", "硬字幕（烧录到视频）"]
            
            self.subtitle_style_container.setVisible(show_style)
            self.subtitle_preview_label.setVisible(show_style)
            
            # 控制双语字幕选项的可见性
            if hasattr(self, 'bilingual_checkbox'):
                self.bilingual_checkbox.setVisible(show_bilingual)
            if hasattr(self, 'bilingual_label'):
                self.bilingual_label.setVisible(show_bilingual)
            
            if show_style:
                self.showSubtitlePreview()

        self.subtitle_mode_combo.currentTextChanged.connect(lambda _: _toggle_subtitle_style())
        _toggle_subtitle_style()

        def _style_changed():
            self._onSubtitleStyleChanged()

        self.subtitle_font_combo.currentFontChanged.connect(lambda _: _style_changed())
        self.subtitle_font_size.valueChanged.connect(lambda _: _style_changed())
        self.subtitle_outline_width.valueChanged.connect(lambda _: _style_changed())
        self.subtitle_position_combo.currentTextChanged.connect(lambda _: _style_changed())
        QTimer.singleShot(0, self.showSubtitlePreview)
        
        # 初始化双语字幕选项的可见性
        _toggle_subtitle_style()
        
        # 配置操作按钮
        config_buttons_layout = QHBoxLayout()
        
        self.apply_to_all_btn = QPushButton("应用到所有文件")
        self.apply_to_all_btn.setToolTip("将当前配置应用到所有文件")
        self.apply_to_all_btn.clicked.connect(self.applyConfigToAll)
        self.apply_to_all_btn.setVisible(False)  # 仅在单独配置模式下显示
        
        self.reset_config_btn = QPushButton("重置为默认")
        self.reset_config_btn.setToolTip("重置当前配置为默认值")
        self.reset_config_btn.clicked.connect(self.resetCurrentConfig)
        
        config_buttons_layout.addWidget(self.apply_to_all_btn)
        config_buttons_layout.addWidget(self.reset_config_btn)
        config_buttons_layout.addStretch()
        
        # 字幕显示区域
        subtitle_group = QGroupBox("字幕展示")
        subtitle_layout = QVBoxLayout(subtitle_group)
        subtitle_layout.setSpacing(8)
        subtitle_layout.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        
        # 文件选择器
        subtitle_file_layout = QHBoxLayout()
        subtitle_file_layout.setAlignment(Qt.AlignLeft)  # 左对齐
        
        subtitle_file_label = QLabel("查看文件:")
        subtitle_file_label.setStyleSheet("font-weight: bold; color: #333;")
        subtitle_file_label.setAlignment(Qt.AlignLeft)
        
        self.subtitle_file_combo = QComboBox()
        self.subtitle_file_combo.addItem("请先添加文件...")
        self.subtitle_file_combo.setMinimumWidth(200)
        self.subtitle_file_combo.currentTextChanged.connect(self.onSubtitleFileChanged)
        
        subtitle_file_layout.addWidget(subtitle_file_label)
        subtitle_file_layout.addWidget(self.subtitle_file_combo)
        subtitle_file_layout.addStretch()
        
        # 字幕标签页
        self.subtitle_tabs = QTabWidget()
        # 交由布局与分割器控制高度
        
        # 原始字幕页
        original_subtitle_widget = QWidget()
        original_subtitle_layout = QVBoxLayout(original_subtitle_widget)
        original_subtitle_layout.setContentsMargins(5, 5, 5, 5)
        
        self.original_subtitle_text = QTextEdit()
        self.original_subtitle_text.setPlaceholderText(
            "原始字幕将在处理时显示...\n\n"
            "💡 提示：\n"
            "  • 关联字幕后内容会显示在这里\n"
            "  • 您可以直接编辑修改字幕内容\n"
            "  • 编辑后的内容将在处理时自动使用"
        )
        self.original_subtitle_text.setReadOnly(False)  # 允许编辑
        self.original_subtitle_text.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: #fafafa;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 10px;
                padding: 5px;
            }
        """)
        
        original_subtitle_layout.addWidget(self.original_subtitle_text)
        self.subtitle_tabs.addTab(original_subtitle_widget, "原始字幕")
        
        # 转换后字幕页
        converted_subtitle_widget = QWidget()
        converted_subtitle_layout = QVBoxLayout(converted_subtitle_widget)
        converted_subtitle_layout.setContentsMargins(5, 5, 5, 5)
        
        self.converted_subtitle_text = QTextEdit()
        self.converted_subtitle_text.setPlaceholderText("转换后字幕将在处理完成后显示...")
        self.converted_subtitle_text.setReadOnly(True)
        self.converted_subtitle_text.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: #fafafa;
                font-family: 'Consolas', 'Monaco', monospace;
                font-size: 10px;
                padding: 5px;
            }
        """)
        
        converted_subtitle_layout.addWidget(self.converted_subtitle_text)
        self.subtitle_tabs.addTab(converted_subtitle_widget, "转换后字幕")
        
        # 字幕操作按钮
        subtitle_buttons_layout = QHBoxLayout()
        subtitle_buttons_layout.setAlignment(Qt.AlignLeft)  # 左对齐
        
        self.clear_subtitles_btn = QPushButton("清空字幕")
        self.clear_subtitles_btn.setMaximumWidth(80)
        self.clear_subtitles_btn.clicked.connect(self.clearSubtitles)
        
        self.export_subtitle_btn = QPushButton("导出字幕")
        self.export_subtitle_btn.setMaximumWidth(80)
        self.export_subtitle_btn.clicked.connect(self.exportCurrentSubtitle)
        self.export_subtitle_btn.setEnabled(False)
        
        subtitle_buttons_layout.addWidget(self.clear_subtitles_btn)
        subtitle_buttons_layout.addWidget(self.export_subtitle_btn)
        
        # 审核确认按钮 - 只有在等待审核时才显示
        self.confirm_review_btn = QPushButton("✓ 确认并继续")
        self.confirm_review_btn.setStyleSheet("""
            QPushButton { 
                background-color: #4CAF50; 
                color: white; 
                font-weight: bold; 
                padding: 5px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        self.confirm_review_btn.clicked.connect(self._confirmCurrentReview)
        self.confirm_review_btn.setVisible(False)
        subtitle_buttons_layout.addWidget(self.confirm_review_btn)
        
        subtitle_buttons_layout.addStretch()
        
        subtitle_layout.addLayout(subtitle_file_layout)
        subtitle_layout.addWidget(self.subtitle_tabs)
        subtitle_layout.addLayout(subtitle_buttons_layout)
        
        # 字幕数据存储
        self.subtitle_data = {}  # 存储每个文件的字幕数据 {file_path: {'original': str, 'converted': str}}
        
        # 组装配置面板
        config_container_layout.addWidget(self.file_selection_label)
        config_container_layout.addWidget(self.current_config_file_label)
        config_container_layout.addWidget(conversion_group)
        config_container_layout.addWidget(voice_params_group)
        config_container_layout.addWidget(subtitle_settings_group)
        config_container_layout.addLayout(config_buttons_layout)
        # 将字幕模块与其它配置保持左对齐一致
        config_container_layout.addWidget(subtitle_group)
        config_container_layout.addStretch()
        
        right_layout.addWidget(self.config_container)
        
        # 【优化】使用QScrollArea包裹左右面板，保证在小屏下可滚动
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setWidget(left_panel_widget)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_scroll.setWidget(right_widget)

        # 【优化】将左右面板添加到 QSplitter 中
        main_content_splitter.addWidget(left_scroll)
        main_content_splitter.addWidget(right_scroll)
        main_content_splitter.setStretchFactor(0, 1)  # 左侧初始比例为1
        main_content_splitter.setStretchFactor(1, 1)  # 右侧初始比例为1
        main_content_splitter.setCollapsible(0, False)  # 不允许左侧面板被完全折叠
        main_content_splitter.setCollapsible(1, False)  # 不允许右侧面板被完全折叠
        
        layout.addWidget(main_content_splitter)
        # 仅保留内容区并占满空间
        layout.setStretch(0, 1)
    
    def addFiles(self):
        """添加文件"""
        try:
            files, _ = QFileDialog.getOpenFileNames(
                self, "选择视频文件", "",
                "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv);;所有文件 (*)"
            )
            
            if files:
                added_count = 0
                for file_path in files:
                    # 标准化路径格式，确保重复检查的准确性
                    normalized_path = self.normalizePath(file_path)
                    
                    # 检查是否已存在（使用标准化路径比较）
                    normalized_existing_paths = [self.normalizePath(p) for p in self.file_list]
                    
                    if normalized_path not in normalized_existing_paths:
                        self.file_list.append(file_path)  # 保存原始路径
                        item = QListWidgetItem(os.path.basename(file_path))
                        item.setData(Qt.UserRole, file_path)
                        item.setToolTip(file_path)
                        self.refreshFileItemSubtitleStatus(item)
                        self.file_list_widget.addItem(item)
                        added_count += 1
                
                # 安全更新UI组件
                    self.updateFileCount()
                self.updateSubtitleFileList()  # 更新字幕文件列表
                if added_count > 0:
                    self.addLog(f"添加了 {added_count} 个视频文件")
                else:
                    self.addLog("所有选择的文件都已存在于列表中")
                    
        except Exception as e:
            print(f"添加文件时出错: {e}")
            try:
                    self.addLog(f"添加文件失败: {str(e)}")
            except:
                pass
    
    def addFolder(self):
        """添加文件夹中的所有视频"""
        try:
            folder_path = QFileDialog.getExistingDirectory(
                self, "选择包含视频文件的文件夹"
            )
            
            if folder_path:
                video_extensions = ['.mp4', '.avi', '.mkv', '.mov', '.wmv']
                added_count = 0
                skipped_count = 0
                
                # 预先标准化现有文件路径列表
                normalized_existing_paths = [self.normalizePath(p) for p in self.file_list]
                
                for root, dirs, files in os.walk(folder_path):
                    for file in files:
                        if any(file.lower().endswith(ext) for ext in video_extensions):
                            file_path = os.path.join(root, file)
                            # 标准化路径格式
                            normalized_path = self.normalizePath(file_path)
                            
                            # 防止重复添加
                            if normalized_path not in normalized_existing_paths:
                                self.file_list.append(file_path)  # 保存原始路径
                                normalized_existing_paths.append(normalized_path)  # 更新已存在列表
                                item = QListWidgetItem(file)
                                item.setData(Qt.UserRole, file_path)
                                item.setToolTip(file_path)
                                self.refreshFileItemSubtitleStatus(item)
                                self.file_list_widget.addItem(item)
                                added_count += 1
                            else:
                                skipped_count += 1
                
                # 安全更新UI组件
                    self.updateFileCount()
                self.updateSubtitleFileList()  # 更新字幕文件列表
                log_message = f"从文件夹添加了 {added_count} 个视频文件"
                if skipped_count > 0:
                    log_message += f"，跳过 {skipped_count} 个重复文件"
                self.addLog(log_message)
                
        except Exception as e:
            print(f"添加文件夹时出错: {e}")
            try:
                    self.addLog(f"添加文件夹失败: {str(e)}")
            except:
                pass
    
    def attachExternalSubtitle(self):
        """关联外部字幕文件"""
        selected_items = self.file_list_widget.selectedItems()
        if not selected_items:
            QMessageBox.information(self, "提示", "请选择需要关联字幕的文件")
            return

        subtitle_path, _ = QFileDialog.getOpenFileName(
            self, "选择字幕文件", "",
            "字幕文件 (*.srt *.ass *.vtt);;所有文件 (*)"
        )
        if not subtitle_path:
            return

        normalized_subtitle = self.normalizePath(subtitle_path)
        attached_files = []
        for item in selected_items:
            file_path = item.data(Qt.UserRole)
            if not file_path:
                continue
            norm_video = self.normalizePath(file_path)
            self.manual_subtitles[norm_video] = normalized_subtitle
            self.refreshFileItemSubtitleStatus(item)
            attached_files.append(os.path.basename(file_path))

        if attached_files:
            # 读取并显示字幕内容
            try:
                with open(subtitle_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 为每个关联的文件保存字幕内容
                for item in selected_items:
                    file_path = item.data(Qt.UserRole)
                    if file_path:
                        self.updateSubtitleData(file_path, 'original', content)
                
                self.addLog(f"已为 {len(attached_files)} 个文件关联字幕: {os.path.basename(subtitle_path)}")
                
                # 显示提示
                message = (
                    f"🎉 成功关联 {len(attached_files)} 个文件\n\n"
                    f"📝 字幕内容已加载到下方字幕展示区\n"
                    f"✅ 处理时将跳过语音识别，直接使用此字幕\n"
                    f"🚀 您仍然可以在审核阶段编辑字幕"
                )
                QMessageBox.information(self, "成功", message)
                
            except Exception as e:
                print(f"读取字幕内容失败: {e}")
                self.addLog(f"已为 {len(attached_files)} 个文件关联字幕: {os.path.basename(subtitle_path)}")
        else:
            QMessageBox.warning(self, "提示", "未关联任何文件的字幕")

        self.updateSubtitleFileList()

    def detachExternalSubtitle(self):
        """移除外部字幕关联"""
        selected_items = self.file_list_widget.selectedItems()
        if not selected_items:
            QMessageBox.information(self, "提示", "请选择需要移除字幕的文件")
            return

        removed = 0
        for item in selected_items:
            file_path = item.data(Qt.UserRole)
            if not file_path:
                continue
            norm_video = self.normalizePath(file_path)
            if norm_video in self.manual_subtitles:
                self.manual_subtitles.pop(norm_video, None)
                self.refreshFileItemSubtitleStatus(item)
                removed += 1

        if removed:
            self.addLog(f"已移除 {removed} 个文件的外部字幕关联")
        else:
            QMessageBox.information(self, "提示", "所选文件没有外部字幕关联")

        self.updateSubtitleFileList()

    def normalizePath(self, path):
        try:
            return os.path.normpath(os.path.abspath(path)).replace('\\', '/')
        except Exception:
            return path

    def refreshFileItemSubtitleStatus(self, item):
        if not item:
            return
        file_path = item.data(Qt.UserRole)
        if not file_path:
            return
        display_name = os.path.basename(file_path)
        normalized = self.normalizePath(file_path)
        subtitle_path = self.manual_subtitles.get(normalized)
        if subtitle_path:
            display_name += " [自带字幕]"
            item.setToolTip(f"{file_path}\n字幕: {subtitle_path}")
        else:
            item.setToolTip(file_path)
        item.setText(display_name)

    def removeSelected(self):
        """移除选中的文件"""
        selected_items = self.file_list_widget.selectedItems()
        if not selected_items:
            QMessageBox.information(self, "提示", "请先选择要移除的文件")
            return
            
        removed_files = []
        for item in selected_items:
            row = self.file_list_widget.row(item)
            file_path = item.data(Qt.UserRole) if item.data(Qt.UserRole) else self.file_list[row] if row < len(self.file_list) else None
            
            if file_path:
                removed_files.append(os.path.basename(file_path))
                # 同时移除配置
                if hasattr(self, 'file_configs') and file_path in self.file_configs:
                    del self.file_configs[file_path]
            
            self.file_list_widget.takeItem(row)
            if row < len(self.file_list):
                self.file_list.pop(row)
        
        # 记录移除操作日志
        if removed_files:
            if len(removed_files) == 1:
                self.addLog(f"🗑️ 已移除文件: {removed_files[0]}")
            else:
                self.addLog(f"🗑️ 已移除 {len(removed_files)} 个文件: {', '.join(removed_files[:3])}{' 等' if len(removed_files) > 3 else ''}")
        
        self.updateFileCount()
        self.updateSubtitleFileList()  # 更新字幕文件列表
    
    def showSubtitlePreview(self):
        """更新字幕样式预览区域"""
        try:
            from PyQt5.QtGui import QPainter, QColor, QFont, QPixmap
            if not hasattr(self, 'subtitle_preview_label') or self.subtitle_preview_label is None:
                return

            label = self.subtitle_preview_label
            base_width = max(label.width(), 360)
            base_height = max(label.height(), 180)
            pix = QPixmap(base_width, base_height)
            pix.fill(QColor('#202020'))

            painter = QPainter(pix)
            painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)

            # 检查是否启用双语字幕
            is_bilingual = hasattr(self, 'bilingual_checkbox') and self.bilingual_checkbox.isChecked()
            
            family = self.subtitle_font_combo.currentFont().family() if hasattr(self, 'subtitle_font_combo') else 'Sans'
            size = self.subtitle_font_size.value() if hasattr(self, 'subtitle_font_size') else 20
            painter.setFont(QFont(family, size))

            metrics = painter.fontMetrics()
            line_height = metrics.height()  # 单行高度
            
            font_color = self.subtitle_font_color_btn.property('pickedColor') if hasattr(self, 'subtitle_font_color_btn') else '#FFFFFF'
            outline_color = self.subtitle_outline_color_btn.property('pickedColor') if hasattr(self, 'subtitle_outline_color_btn') else '#000000'
            outline_width = int(self.subtitle_outline_width.value()) if hasattr(self, 'subtitle_outline_width') else 1
            position = self.subtitle_position_combo.currentText() if hasattr(self, 'subtitle_position_combo') else '底部居中'

            margin_x = 24
            margin_y = 24
            line_spacing = 4  # 两行之间的间距

            if is_bilingual:
                # 双语字幕：两行分别显示
                text_line1 = "示例字幕"
                text_line2 = "Sample Subtitle"
                
                text_width1 = metrics.horizontalAdvance(text_line1) if hasattr(metrics, 'horizontalAdvance') else metrics.width(text_line1)
                text_width2 = metrics.horizontalAdvance(text_line2) if hasattr(metrics, 'horizontalAdvance') else metrics.width(text_line2)
                max_text_width = max(text_width1, text_width2)
                total_height = line_height * 2 + line_spacing
                
                # 计算双行文本的位置
                def compute_bilingual_xy(pos):
                    if pos == '顶部居中':
                        y1 = margin_y + metrics.ascent()
                        return ((base_width - text_width1) // 2, y1, (base_width - text_width2) // 2, y1 + line_height + line_spacing)
                    if pos == '中部居中':
                        y1 = (base_height - total_height) // 2 + metrics.ascent()
                        return ((base_width - text_width1) // 2, y1, (base_width - text_width2) // 2, y1 + line_height + line_spacing)
                    if pos == '左下':
                        y1 = base_height - margin_y - line_height - line_spacing
                        return (margin_x, y1, margin_x, y1 + line_height + line_spacing)
                    if pos == '右下':
                        y1 = base_height - margin_y - line_height - line_spacing
                        return (base_width - text_width1 - margin_x, y1, base_width - text_width2 - margin_x, y1 + line_height + line_spacing)
                    if pos == '左上':
                        y1 = margin_y + metrics.ascent()
                        return (margin_x, y1, margin_x, y1 + line_height + line_spacing)
                    if pos == '右上':
                        y1 = margin_y + metrics.ascent()
                        return (base_width - text_width1 - margin_x, y1, base_width - text_width2 - margin_x, y1 + line_height + line_spacing)
                    if pos == '左中':
                        y1 = (base_height - total_height) // 2 + metrics.ascent()
                        return (margin_x, y1, margin_x, y1 + line_height + line_spacing)
                    if pos == '右中':
                        y1 = (base_height - total_height) // 2 + metrics.ascent()
                        return (base_width - text_width1 - margin_x, y1, base_width - text_width2 - margin_x, y1 + line_height + line_spacing)
                    # 默认：底部居中
                    y1 = base_height - margin_y - line_height - line_spacing
                    return ((base_width - text_width1) // 2, y1, (base_width - text_width2) // 2, y1 + line_height + line_spacing)

                x1, y1, x2, y2 = compute_bilingual_xy(position)
                
                # 绘制描边和文字 - 第一行
                outline_width = max(0, outline_width)
                if outline_width:
                    painter.setPen(QColor(outline_color or '#000000'))
                    for dx in range(-outline_width, outline_width + 1):
                        for dy in range(-outline_width, outline_width + 1):
                            if dx == 0 and dy == 0:
                                continue
                            painter.drawText(x1 + dx, y1 + dy, text_line1)
                            painter.drawText(x2 + dx, y2 + dy, text_line2)

                painter.setPen(QColor(font_color or '#FFFFFF'))
                painter.drawText(x1, y1, text_line1)
                painter.drawText(x2, y2, text_line2)
            else:
                # 单语字幕
                text = "示例字幕"
                text_width = metrics.horizontalAdvance(text) if hasattr(metrics, 'horizontalAdvance') else metrics.width(text)
                text_height = metrics.ascent()

                def compute_xy(pos):
                    if pos == '顶部居中':
                        return ((base_width - text_width) // 2, margin_y + text_height)
                    if pos == '中部居中':
                        return ((base_width - text_width) // 2, base_height // 2)
                    if pos == '左下':
                        return (margin_x, base_height - margin_y)
                    if pos == '右下':
                        return (base_width - text_width - margin_x, base_height - margin_y)
                    if pos == '左上':
                        return (margin_x, margin_y + text_height)
                    if pos == '右上':
                        return (base_width - text_width - margin_x, margin_y + text_height)
                    if pos == '左中':
                        return (margin_x, base_height // 2)
                    if pos == '右中':
                        return (base_width - text_width - margin_x, base_height // 2)
                    return ((base_width - text_width) // 2, base_height - margin_y)

                x, y = compute_xy(position)

                outline_width = max(0, outline_width)
                if outline_width:
                    painter.setPen(QColor(outline_color or '#000000'))
                    for dx in range(-outline_width, outline_width + 1):
                        for dy in range(-outline_width, outline_width + 1):
                            if dx == 0 and dy == 0:
                                continue
                            painter.drawText(x + dx, y + dy, text)

                painter.setPen(QColor(font_color or '#FFFFFF'))
                painter.drawText(x, y, text)
            
            painter.end()

            target_size = label.size()
            if not target_size.isEmpty():
                pix = pix.scaled(target_size, Qt.KeepAspectRatio, Qt.SmoothTransformation)

            label.setPixmap(pix)
            label.setText("")

        except Exception as e:
            print(f"字幕预览更新失败: {e}")

    def _onSubtitleStyleChanged(self):
        """字幕样式或位置调整时刷新预览并保存配置"""
        self.showSubtitlePreview()
        self.onConfigChanged()

    def _createSubtitleColorSwatch(self, default_color):
        button = QPushButton()
        button.setObjectName('batchSubtitleColorSwatch')
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(40, 22)
        button.setFocusPolicy(Qt.NoFocus)
        self._applySubtitleColor(button, default_color)
        button.clicked.connect(lambda _, btn=button: self._chooseSubtitleColor(btn))
        return button

    def _applySubtitleColor(self, button, color):
        q_color = QColor(color).name()
        button.setProperty('pickedColor', q_color)
        button.setStyleSheet(self._subtitleColorButtonStyle(q_color))

    def _subtitleColorButtonStyle(self, color):
        return (
            "QPushButton#batchSubtitleColorSwatch {"
            f" background-color: {color};"
            " border: 1px solid #5a5a5a;"
            " border-radius: 4px;"
            "}"
            "QPushButton#batchSubtitleColorSwatch:hover { border-color: #8a8a8a; }"
        )

    def _chooseSubtitleColor(self, button):
        current = QColor(button.property('pickedColor') or '#FFFFFF')
        color = QColorDialog.getColor(current, self, "选择颜色")
        if color.isValid():
            self._applySubtitleColor(button, color.name())
            self._onSubtitleStyleChanged()

    def clearList(self):
        """清空文件列表"""
        if not self.file_list:
            QMessageBox.information(self, "提示", "文件列表已经为空")
            return
            
        file_count = len(self.file_list)
        self.file_list_widget.clear()
        self.file_list.clear()
        
        # 清空配置
        if hasattr(self, 'file_configs'):
            self.file_configs.clear()
        
        # 记录清空操作日志
        self.addLog(f"🧹 已清空文件列表 (共移除 {file_count} 个文件)")
        
        self.updateFileCount()
        self.updateSubtitleFileList()  # 更新字幕文件列表
    
    def updateFileCount(self):
        """更新文件数量显示"""
        try:
            count = len(self.file_list)
            if hasattr(self, 'file_count_label'):
                self.file_count_label.setText(f"已添加 {count} 个文件")
                print(f"文件数量更新: {count}")
            
            # 更新配置模式显示
            if hasattr(self, 'individual_config_radio') and self.individual_config_radio.isChecked():
                self.updateConfigPanelForIndividual()
                
        except RuntimeError as e:
            # Qt对象已被删除，使用控制台输出
            print(f"文件数量更新 (控制台): {len(self.file_list)} 个文件")
        except Exception as e:
            print(f"更新文件数量失败: {e}")
    
    def selectOutputDir(self):
        """选择输出目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_dir or "")
        if dir_path:
            self.output_dir = dir_path
            self.output_path_label.setText(self.output_dir)
    
    def startBatchProcessing(self):
        """开始批量处理"""
        if not self.file_list:
            QMessageBox.warning(self, "警告", "请先添加要处理的文件！")
            return
        
        if not self.output_dir:
            QMessageBox.warning(self, "警告", "请先选择输出目录！")
            return
        
        try:
            # 获取配置信息
            if self.individual_config_radio.isChecked():
                # 单独配置模式 - 检查是否所有文件都有配置
                missing_configs = []
                for file_path in self.file_list:
                    if file_path not in self.file_configs:
                        missing_configs.append(os.path.basename(file_path))
                
                if missing_configs:
                    missing_list = '\n'.join(missing_configs[:5])  # 只显示前5个
                    if len(missing_configs) > 5:
                        missing_list += f'\n... 还有 {len(missing_configs) - 5} 个文件'
                    
                    QMessageBox.warning(
                        self, "配置不完整", 
                        f"以下文件尚未配置，请先配置后再开始处理：\n\n{missing_list}"
                    )
                    return
                
                file_configs = self.file_configs.copy()
                global_config = None
            else:
                # 统一配置模式
                conversion_type = self.conversion_combo.currentText()
                
                # 根据转换类型选择对应的发音人
                if conversion_type in ["英文转英文", "中文转英文"]:
                    voice_type = self.voice_combo_en.currentText().split(' (')[0]
                elif conversion_type in ["中文转中文", "英文转中文"]:
                    voice_type = self.voice_combo_cn.currentText().split(' (')[0]
                else:  # 智能转换，传递两种发音人，让ProcessThread动态选择
                    voice_type = "auto_detect"  # 特殊标记，表示需要动态选择
                
                speed = self.speed_slider.value()
                volume = self.volume_slider.value()
                quality = self.quality_combo.currentText()
                subtitle_mode = self.subtitle_mode_combo.currentText()      # 字幕嵌入模式
                generate_bilingual = self.bilingual_checkbox.isChecked()   # 双语字幕选项
                
                voice_params = {
                    'voice_type': voice_type,
                    'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],
                    'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],
                    'speed': speed,
                    'volume': volume,
                    'quality': quality,
                    'subtitle_mode': subtitle_mode,
                    'generate_bilingual': generate_bilingual,
                    'subtitle_style': {
                        'font_family': self.subtitle_font_combo.currentFont().family(),
                        'font_size': self.subtitle_font_size.value(),
                        'font_color': self.subtitle_font_color_btn.property('pickedColor') or '#FFFFFF',
                        'outline_color': self.subtitle_outline_color_btn.property('pickedColor') or '#000000',
                        'outline_width': self.subtitle_outline_width.value(),
                        'position': self.subtitle_position_combo.currentText(),
                    }
                }
        
                global_config = {
                    'conversion_type': conversion_type,
                    **voice_params
                }
                
                file_configs = None
            
            # 重置进度
            self.overall_progress.setValue(0)
            self.current_file_progress.setValue(0)
            self.status_label.setText("状态: 正在准备...")
            self.current_file_label.setText("当前文件: 准备中...")
            
            # 禁用控件
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.add_files_btn.setEnabled(False)
            self.add_folder_btn.setEnabled(False)
            self.remove_btn.setEnabled(False)
            self.clear_btn.setEnabled(False)
            
            # 保留历史日志，添加分隔符
            if self.log_text.toPlainText().strip():
                self.addLog("=" * 50)
                self.addLog("🚀 开始新的批量处理任务")
                self.addLog("=" * 50)
            else:
                self.addLog("🚀 开始批量处理...")
            
            # 获取并发数量设置
            if self.global_config_radio.isChecked():
                concurrent_count = self.concurrent_combo.currentIndex() + 1  # 0-3对应1-4个文件
            else:
                # 在单独配置模式下，使用第一个文件的并发设置，或默认值
                concurrent_count = 1
                if self.file_list and self.file_list[0] in self.file_configs:
                    concurrent_count = self.file_configs[self.file_list[0]].get('concurrent_count', 1)
                elif hasattr(self, 'concurrent_combo'):
                    concurrent_count = self.concurrent_combo.currentIndex() + 1
            
            # 启动处理线程
            self.process_thread = BatchProcessThread(
                self.file_list, 
                self.output_dir, 
                file_configs,
                global_config,
                concurrent_count,
                self.manual_subtitles  # 传递手动关联的字幕
            )
            
            # 连接信号和槽
            self.process_thread.progress.connect(self.updateBatchProgress)
            self.process_thread.current_file.connect(self.updateCurrentFile)
            self.process_thread.file_completed.connect(self.onFileCompleted)
            self.process_thread.all_completed.connect(self.onAllCompleted)
            self.process_thread.subtitle_generated.connect(self.updateSubtitleData)
            self.process_thread.step_progress.connect(self.updateStepProgress)
            self.process_thread.review_requested.connect(self.onReviewRequested)  # 字幕审核请求
            self.process_thread.file_progress.connect(self.updateCurrentFileProgress)  # 当前文件进度
        
        # 启动线程
            self.process_thread.start()
            
            # 记录批处理开始时间
            self.batch_start_time = time.time()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"启动批量处理失败: {str(e)}")
            print(f"批量处理启动错误: {e}")
            import traceback
            traceback.print_exc()
            
            # 恢复控件状态
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.add_files_btn.setEnabled(True)
            self.add_folder_btn.setEnabled(True)
            self.remove_btn.setEnabled(True)
            self.clear_btn.setEnabled(True)

    def updateBatchProgress(self, progress):
        """更新总体进度"""
        try:
            if hasattr(self, 'overall_progress'):
                self.overall_progress.setValue(progress)
                self.overall_progress_label.setText(f"总体进度: {progress}%")
        except Exception as e:
            print(f"更新总体进度失败: {e}")
    
    def updateCurrentFile(self, file_name):
        """更新当前处理的文件"""
        try:
            if hasattr(self, 'current_file_label'):
                # 检查是否包含步骤信息
                if "正在处理:" in file_name:
                    # 如果是来自线程的详细信息，直接显示
                    self.current_file_label.setText(f"当前文件: {file_name}")
                    self.status_label.setText(f"状态: {file_name}")
                else:
                    # 否则按原方式处理
                    short_name = os.path.basename(file_name)
                    self.current_file_label.setText(f"当前文件: {short_name}")
                    self.status_label.setText(f"正在处理: {short_name}")
                
                # 重置当前文件进度
                if hasattr(self, 'current_file_progress'):
                    self.current_file_progress.setValue(0)
        except Exception as e:
            print(f"更新当前文件失败: {e}")
    
    def updateStepProgress(self, step_name, detail_message):
        """更新处理步骤进度"""
        try:
            # 更新状态标签显示详细步骤
            if hasattr(self, 'status_label'):
                self.status_label.setText(f"状态: {step_name} - {detail_message}")
            
            # 在日志中记录步骤进度
            if step_name.startswith("步骤"):
                self.addLog(f"📋 {step_name}: {detail_message}")
            elif step_name == "错误":
                self.addLog(f"❌ 错误: {detail_message}")
            else:
                self.addLog(f"ℹ️ {step_name}: {detail_message}")
                
        except Exception as e:
            print(f"更新步骤进度失败: {e}")

    def updateCurrentFileProgress(self, progress):
        """更新当前文件的处理进度"""
        try:
            if hasattr(self, 'current_file_progress'):
                self.current_file_progress.setValue(progress)
        except Exception as e:
            print(f"更新当前文件进度失败: {e}")
    
    def onFileCompleted(self, file_path, success, message):
        """文件处理完成"""
        try:
            short_name = os.path.basename(file_path)
            if success:
                self.addLog(f"✅ {short_name} 处理成功")
                self.current_file_progress.setValue(100)
            else:
                self.addLog(f"❌ {short_name} 处理失败: {message}")
                self.current_file_progress.setValue(0)
        except Exception as e:
            print(f"文件完成处理失败: {e}")
    
    def getVideoDuration(self, video_path):
        """获取视频时长（秒）
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            float: 视频时长（秒），失败返回 0
        """
        try:
            import subprocess
            import json
            
            # 方法1：使用 FFprobe 获取视频时长
            current_dir = os.path.dirname(os.path.abspath(__file__))
            ffprobe_paths = [
                os.path.join(current_dir, 'ffmpeg', 'bin', 'ffprobe.exe'),
                os.path.join(current_dir, 'ffprobe.exe'),
                'ffprobe'  # 系统 PATH
            ]
            
            ffprobe_path = None
            for path in ffprobe_paths:
                if os.path.exists(path) or path == 'ffprobe':
                    ffprobe_path = path
                    break
            
            if ffprobe_path:
                cmd = [
                    ffprobe_path, '-v', 'quiet',
                    '-print_format', 'json',
                    '-show_format',
                    video_path
                ]
                
                # 修复：添加 errors='replace' 避免编码错误
                result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=30)
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    duration = float(data.get('format', {}).get('duration', 0))
                    if duration > 0:
                        return duration
            
        except Exception as e:
            print(f"FFprobe获取视频时长失败: {e}")
        
        # 方法2：使用 MoviePy 作为备选
        try:
            from moviepy.editor import VideoFileClip
            clip = VideoFileClip(video_path)
            duration = clip.duration
            clip.close()
            return duration if duration > 0 else 0
        except Exception as e:
            print(f"MoviePy获取视频时长失败: {e}")
        
        return 0
    
    def formatDuration(self, seconds):
        """格式化时长为可读字符串"""
        if seconds <= 0:
            return "未知"
        
        seconds = int(seconds)
        if seconds < 60:
            return f"{seconds}秒"
        elif seconds < 3600:
            minutes = seconds // 60
            secs = seconds % 60
            if secs > 0:
                return f"{minutes}分{secs}秒"
            else:
                return f"{minutes}分钟"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}小时{minutes}分钟"
    
    def getTotalVideoDuration(self):
        """计算所有视频文件的总时长"""
        total_duration = 0
        for video_path in self.file_list:
            duration = self.getVideoDuration(video_path)
            total_duration += duration
        return total_duration
    
    def onAllCompleted(self):
        """所有文件处理完成"""
        try:
            self.status_label.setText("状态: 批量处理完成")
            self.current_file_label.setText("当前文件: 全部完成")
            self.overall_progress.setValue(100)
            self.current_file_progress.setValue(100)
            
            # 计算处理耗时
            elapsed_time = 0
            elapsed_text = "未知"
            if hasattr(self, 'batch_start_time'):
                elapsed_time = time.time() - self.batch_start_time
                elapsed_text = self.formatDuration(elapsed_time)
            
            # 计算视频总时长
            total_video_duration = self.getTotalVideoDuration()
            video_duration_text = self.formatDuration(total_video_duration)
            
            # 计算处理效率
            efficiency_text = ""
            if elapsed_time > 0 and total_video_duration > 0:
                efficiency = total_video_duration / elapsed_time
                efficiency_text = f"\n📊 处理效率: {efficiency:.1f}倍速"
            
            # 恢复控件状态
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.add_files_btn.setEnabled(True)
            self.add_folder_btn.setEnabled(True)
            self.remove_btn.setEnabled(True)
            self.clear_btn.setEnabled(True)
        
            # 显示完成对话框
            completion_msg = (
                f"批量处理已完成！\n"
                f"处理了 {len(self.file_list)} 个文件。\n\n"
                f"🎬 视频总时长: {video_duration_text}\n"
                f"⏱️ 总处理耗时: {elapsed_text}"
                f"{efficiency_text}"
            )
            QMessageBox.information(self, "处理完成", completion_msg)
            
            # 添加日志
            self.addLog(f"✅ 批量处理完成 - 视频总时长: {video_duration_text}, 处理耗时: {elapsed_text}")
            
        except Exception as e:
            print(f"完成处理失败: {e}")

    
    def stopBatchProcessing(self):
        """停止批量处理"""
        try:
            if self.process_thread and self.process_thread.isRunning():
                self.addLog("正在停止处理...")
                self.process_thread.is_running = False
                self.process_thread.quit()
                self.process_thread.wait(3000)  # 等待3秒
                
                if self.process_thread.isRunning():
                    self.process_thread.terminate()
                    self.process_thread.wait(2000)
                
                self.addLog("处理已停止")
                
            # 重置UI状态
            self.start_btn.setEnabled(True)
            self.start_btn.setText("开始批量处理")
            self.stop_btn.setEnabled(False)
            self.status_label.setText("状态: 处理已停止")
            
        except Exception as e:
            self.addLog(f"停止处理时出错: {e}")
            print(f"停止处理失败: {e}")
    
    def addLog(self, message):
        """添加日志信息 - 增强版本，防止Qt对象被删除的错误"""
        import datetime
        timestamp = datetime.datetime.now().strftime('%H:%M:%S')
        formatted_message = f"[{timestamp}] {message}"
        
        try:
            # 尝试更新UI日志
            if hasattr(self, 'log_text') and self.log_text is not None:
                # 检查Qt对象是否有效
                try:
                    # 这是一个轻量级的检查，看对象是否还有效
                    self.log_text.objectName()
                    
                    # 如果对象有效，添加日志
                    self.log_text.append(formatted_message)
                    
                    # 滚动到底部
                    cursor = self.log_text.textCursor()
                    cursor.movePosition(cursor.End)
                    self.log_text.setTextCursor(cursor)
                    
                    # 强制刷新UI
                    QApplication.processEvents()
                    
                except RuntimeError:
                    # Qt对象已被删除，回退到控制台输出
                    print(f"日志 (控制台): {formatted_message}")
            else:
                # 如果日志组件不存在，使用控制台输出
                print(f"日志 (控制台): {formatted_message}")
                
        except Exception as e:
            # 任何其他错误，都回退到控制台输出
            print(f"日志 (控制台): {formatted_message}")
            print(f"日志系统错误: {e}")
        
        # 同时输出到控制台（作为备份）
        print(formatted_message)

    def onConfigModeChanged(self):
        """配置模式改变时的处理"""
        is_individual = self.individual_config_radio.isChecked()
        
        # 显示/隐藏相关控件
        self.file_selection_label.setVisible(is_individual and len(self.file_list) == 0)
        self.current_config_file_label.setVisible(is_individual)
        self.apply_to_all_btn.setVisible(is_individual)
        
        if is_individual:
            # 切换到单独配置模式
            self.updateConfigPanelForIndividual()
        else:
            # 切换到统一配置模式
            self.file_selection_label.setVisible(False)
            self.current_config_file_label.setVisible(False)
            self.loadDefaultConfig()

    def onConfigChanged(self):
        """配置改变时的处理"""
        if self.individual_config_radio.isChecked():
            # 在单独配置模式下，保存当前选中文件的配置
            selected_items = self.file_list_widget.selectedItems()
            if selected_items:
                file_path = selected_items[0].data(Qt.UserRole)
                if file_path:
                    self.saveCurrentConfig(file_path)

    def saveCurrentConfig(self, file_path):
        """保存当前配置到指定文件"""
        config = {
            'conversion_type': self.conversion_combo.currentText(),
            'voice_type': self.voice_combo_cn.currentText().split(' (')[0],
            'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],
            'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],
            'speed': self.speed_slider.value(),
            'volume': self.volume_slider.value(),
            'quality': self.quality_combo.currentText(),
            'subtitle_mode': self.subtitle_mode_combo.currentText(),        # 新增：字幕嵌入模式
            'generate_bilingual': self.bilingual_checkbox.isChecked()       # 新增：双语字幕选项
        }
        self.file_configs[file_path] = config
        print(f"已保存文件配置: {os.path.basename(file_path)} -> {config['conversion_type']}, 字幕:{config['subtitle_mode']}, 双语:{config['generate_bilingual']}")

    def loadConfigForFile(self, file_path):
        """加载指定文件的配置"""
        if file_path in self.file_configs:
            config = self.file_configs[file_path]
        else:
            # 如果没有配置，使用默认配置
            config = self.getDefaultConfig()
            self.file_configs[file_path] = config
        
        # 更新UI控件
        self.conversion_combo.setCurrentText(config['conversion_type'])
        
        # 查找匹配的发音人
        voice_type = config['voice_type']
        # 根据voice_type设置对应的发音人
        # 先尝试在中文发音人中查找
        found = False
        for i in range(self.voice_combo_cn.count()):
            if voice_type in self.voice_combo_cn.itemText(i):
                self.voice_combo_cn.setCurrentIndex(i)
                found = True
                break
        
        # 如果在中文发音人中没找到，尝试在英文发音人中查找
        if not found:
            for i in range(self.voice_combo_en.count()):
                if voice_type in self.voice_combo_en.itemText(i):
                    self.voice_combo_en.setCurrentIndex(i)
                    break
        
        self.speed_slider.setValue(config['speed'])
        self.volume_slider.setValue(config['volume'])
        self.quality_combo.setCurrentText(config['quality'])
        
        # 加载字幕相关配置
        subtitle_mode = config.get('subtitle_mode', '不嵌入字幕')
        self.subtitle_mode_combo.setCurrentText(subtitle_mode)
        
        generate_bilingual = config.get('generate_bilingual', False)
        self.bilingual_checkbox.setChecked(generate_bilingual)
        
        print(f"已加载文件配置: {os.path.basename(file_path)} -> {config['conversion_type']}, 字幕:{subtitle_mode}, 双语:{generate_bilingual}")

    def getDefaultConfig(self):
        """获取默认配置（优先使用主界面保存的配置）"""
        # 默认配置
        default_config = {
            'conversion_type': '智能转换',
            'voice_type': 'xiaoyan',
            'speed': 100,
            'volume': 80,
            'quality': '高质量',
            'concurrent_count': 1,
            'subtitle_mode': '不嵌入字幕',          # 新增：字幕嵌入模式
            'generate_bilingual': False,            # 新增：是否生成双语字幕
        }
        
        # 尝试从主界面的config.json读取配置
        try:
            config_file = 'config.json'
            if os.path.exists(config_file):
                with open(config_file, 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                
                # 更新配置（保留现有逻辑，同时支持新格式）
                if 'voice_speed' in saved_config:
                    default_config['speed'] = saved_config.get('voice_speed', 100)
                if 'voice_volume' in saved_config:
                    default_config['volume'] = saved_config.get('voice_volume', 80)
                if 'voice_type' in saved_config:
                    default_config['voice_type'] = saved_config.get('voice_type', 'xiaoyan')
                if 'output_quality' in saved_config:
                    default_config['quality'] = saved_config.get('output_quality', '高质量')
                if 'concurrent_count' in saved_config:
                    default_config['concurrent_count'] = saved_config.get('concurrent_count', 1)
                
                print(f"✓ 已从主界面配置加载设置: 语速{default_config['speed']}%, 音量{default_config['volume']}%, 发音人{default_config['voice_type']}")
                
        except Exception as e:
            print(f"警告: 无法读取主界面配置文件，使用默认配置: {e}")
        
        # 尝试使用config_manager（如果可用）
        if CONFIG_MANAGER_AVAILABLE:
            try:
                voice_config = config_manager.get_voice_config()
                if voice_config:
                    default_config['speed'] = voice_config.get('speed', default_config['speed'])
                    default_config['volume'] = voice_config.get('volume', default_config['volume'])
                    default_config['voice_type'] = voice_config.get('voice_type', default_config['voice_type'])
                    print(f"✓ 已从config_manager加载语音配置")
            except Exception as e:
                print(f"警告: config_manager读取失败: {e}")
        
        return default_config
    
    def reloadConfigFromMainInterface(self):
        """重新从主界面加载配置 - 改进版本，确保配置同步"""
        try:
            print("开始从主界面重新加载配置...")
            
            # 1. 重新从config.json加载最新配置
            if os.path.exists('config.json'):
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    print(f"从config.json加载配置: {list(config.keys())}")
                    
                    # 2. 直接更新界面组件
                    # 更新语速
                    if hasattr(self, 'speed_slider'):
                        self.speed_slider.setValue(config.get('voice_speed', 100))
                        print(f"设置语速: {config.get('voice_speed', 100)}")
                    
                    # 更新音量
                    if hasattr(self, 'volume_slider'):
                        self.volume_slider.setValue(config.get('voice_volume', 80))
                        print(f"设置音量: {config.get('voice_volume', 80)}")
                    
                    # 更新中文发音人设置
                    voice_type_cn = config.get('voice_type_cn', 'xiaoyan (女声·亲和)')
                    for i in range(self.voice_combo_cn.count()):
                        if voice_type_cn.split(' ')[0] in self.voice_combo_cn.itemText(i):
                            self.voice_combo_cn.setCurrentIndex(i)
                            print(f"设置中文发音人: {voice_type_cn} -> 索引 {i}")
                            break
                    
                    # 更新英文发音人设置
                    voice_type_en = config.get('voice_type_en', 'x4_EnUs_Laura_education (女声·教育)')
                    for i in range(self.voice_combo_en.count()):
                        if voice_type_en.split(' ')[0] in self.voice_combo_en.itemText(i):
                            self.voice_combo_en.setCurrentIndex(i)
                            print(f"设置英文发音人: {voice_type_en} -> 索引 {i}")
                            break
                    
                    # 更新转换类型（如果存在）
                    if hasattr(self, 'conversion_combo'):
                        conversion_type = config.get('conversion_type', '智能转换')
                        if conversion_type in [self.conversion_combo.itemText(i) for i in range(self.conversion_combo.count())]:
                            self.conversion_combo.setCurrentText(conversion_type)
                            print(f"设置转换类型: {conversion_type}")
                    
                    # 更新输出质量
                    if hasattr(self, 'quality_combo'):
                        quality = config.get('output_quality', '高质量')
                        self.quality_combo.setCurrentText(quality)
                        print(f"设置输出质量: {quality}")
                    
                    # 更新并发数量
                    if hasattr(self, 'concurrent_combo'):
                        concurrent_count = config.get('concurrent_count', 1)
                        if 1 <= concurrent_count <= 4:
                            self.concurrent_combo.setCurrentIndex(concurrent_count - 1)  # 0-3对应1-4
                            print(f"设置并发数量: {concurrent_count} -> 索引 {concurrent_count - 1}")
                        else:
                            print(f"并发数量超出范围: {concurrent_count}，使用默认值")
                            self.concurrent_combo.setCurrentIndex(0)
                    
                    # 3. 更新全局默认配置缓存
                    self.global_config = self.getDefaultConfig()
                    
                    # 4. 如果在统一配置模式，更新所有文件的配置
                    if hasattr(self, 'uniform_config_radio') and self.uniform_config_radio.isChecked():
                        # 根据转换类型选择对应的发音人
                        conversion_type = self.conversion_combo.currentText()
                        if conversion_type in ["英文转英文", "中文转英文"]:
                            voice_type = self.voice_combo_en.currentText().split(' (')[0]
                        elif conversion_type in ["中文转中文", "英文转中文"]:
                            voice_type = self.voice_combo_cn.currentText().split(' (')[0]
                        else:  # 智能转换，默认使用中文发音人
                            voice_type = self.voice_combo_cn.currentText().split(' (')[0]
                        
                        updated_config = {
                            'conversion_type': conversion_type,
                            'voice_type': voice_type,
                            'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],
                            'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],
                            'speed': self.speed_slider.value() if hasattr(self, 'speed_slider') else config.get('voice_speed', 100),
                            'volume': self.volume_slider.value() if hasattr(self, 'volume_slider') else config.get('voice_volume', 80),
                            'quality': self.quality_combo.currentText() if hasattr(self, 'quality_combo') else config.get('output_quality', '高质量'),
                            'concurrent_count': config.get('concurrent_count', 1)
                        }
                        
                        for file_path in self.file_list:
                            self.file_configs[file_path] = updated_config.copy()
                        
                        print(f"已将统一配置应用到所有 {len(self.file_list)} 个文件")
                    
                    print(f"✅ 批量处理界面配置已更新:")
                    print(f"   语速: {config.get('voice_speed', 100)}")
                    print(f"   音量: {config.get('voice_volume', 80)}")
                    print(f"   发音人: {config.get('voice_type', 'xiaoyan')}")
                    print(f"   并发数: {config.get('concurrent_count', 1)}")
                    print(f"   输出质量: {config.get('output_quality', '高质量')}")
            
            else:
                print("config.json 不存在，使用默认配置")
                self.loadDefaultConfig()
            
            # 5. 刷新当前选中文件的配置显示
            if hasattr(self, 'file_list_widget') and self.file_list_widget.currentRow() >= 0:
                self.onFileSelectionChanged()
            
            return True
            
        except Exception as e:
            print(f"❌ 重新加载配置失败: {e}")
            import traceback
            traceback.print_exc()
            return False

    def loadDefaultConfig(self):
        """加载默认配置到UI"""
        config = self.getDefaultConfig()
        self.conversion_combo.setCurrentText(config['conversion_type'])
        
        voice_type = config['voice_type']
        # 根据voice_type设置对应的发音人
        # 先尝试在中文发音人中查找
        found = False
        for i in range(self.voice_combo_cn.count()):
            if voice_type in self.voice_combo_cn.itemText(i):
                self.voice_combo_cn.setCurrentIndex(i)
                found = True
                break
        
        # 如果在中文发音人中没找到，尝试在英文发音人中查找
        if not found:
            for i in range(self.voice_combo_en.count()):
                if voice_type in self.voice_combo_en.itemText(i):
                    self.voice_combo_en.setCurrentIndex(i)
                    break
        
        self.speed_slider.setValue(config['speed'])
        self.volume_slider.setValue(config['volume'])
        self.quality_combo.setCurrentText(config['quality'])
        concurrent_count = config.get('concurrent_count', 1)
        self.concurrent_combo.setCurrentIndex(concurrent_count - 1)  # 0-3对应1-4个文件

    def applyConfigToAll(self):
        """将当前配置应用到所有文件"""
        if not self.file_list:
            QMessageBox.information(self, "提示", "没有文件可以应用配置")
            return
        
        reply = QMessageBox.question(
            self, 
            "确认操作", 
            f"确定要将当前配置应用到所有 {len(self.file_list)} 个文件吗？\n\n这将覆盖所有文件的现有配置。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            # 根据转换类型选择对应的发音人
            conversion_type = self.conversion_combo.currentText()
            if conversion_type in ["英文转英文", "中文转英文"]:
                voice_type = self.voice_combo_en.currentText().split(' (')[0]
            elif conversion_type in ["中文转中文", "英文转中文"]:
                voice_type = self.voice_combo_cn.currentText().split(' (')[0]
            else:  # 智能转换，传递两种发音人，让ProcessThread动态选择
                voice_type = "auto_detect"  # 特殊标记，表示需要动态选择
            
            current_config = {
                'conversion_type': conversion_type,
                'voice_type': voice_type,
                'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],
                'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],
                'speed': self.speed_slider.value(),
                'volume': self.volume_slider.value(),
                'quality': self.quality_combo.currentText(),
                'concurrent_count': self.concurrent_combo.currentIndex() + 1  # 0-3对应1-4个文件
            }
            
            # 应用配置到所有文件
            for file_path in self.file_list:
                self.file_configs[file_path] = current_config.copy()
            
            QMessageBox.information(self, "完成", f"已将配置应用到所有 {len(self.file_list)} 个文件")
            print(f"已将配置应用到所有文件: {current_config['conversion_type']}")

    def resetCurrentConfig(self):
        """重置当前配置为默认值"""
        if self.individual_config_radio.isChecked():
            selected_items = self.file_list_widget.selectedItems()
            if selected_items:
                file_path = selected_items[0].data(Qt.UserRole)
                if file_path:
                    # 重置选中文件的配置
                    default_config = self.getDefaultConfig()
                    self.file_configs[file_path] = default_config
                    self.loadConfigForFile(file_path)
                    QMessageBox.information(self, "完成", f"已重置 {os.path.basename(file_path)} 的配置")
                else:
                    QMessageBox.information(self, "提示", "请先选择一个文件")
            else:
                QMessageBox.information(self, "提示", "请先选择一个文件")
        else:
            # 统一配置模式下，重置全局配置
            self.loadDefaultConfig()
            QMessageBox.information(self, "完成", "已重置为默认配置")

    def updateConfigPanelForIndividual(self):
        """更新配置面板以支持单独配置模式"""
        if len(self.file_list) == 0:
            self.file_selection_label.setVisible(True)
            self.current_config_file_label.setVisible(False)
        else:
            self.file_selection_label.setVisible(False)
            selected_items = self.file_list_widget.selectedItems()
            if selected_items:
                file_path = selected_items[0].data(Qt.UserRole)
                if file_path:
                    self.current_config_file_label.setText(f"配置文件: {os.path.basename(file_path)}")
                    self.current_config_file_label.setVisible(True)
                    self.file_selection_label.setVisible(False)
                    # 加载该文件的配置
                    self.loadConfigForFile(file_path)
                else:
                    self.current_config_file_label.setVisible(False)
                    self.file_selection_label.setVisible(True)
            else:
                self.current_config_file_label.setText("请选择一个文件进行配置")
                self.current_config_file_label.setVisible(True)

    def onFileSelectionChanged(self):
        """文件选择改变时的处理"""
        selected_items = self.file_list_widget.selectedItems()
        if selected_items:
            file_path = selected_items[0].data(Qt.UserRole)
            if file_path:
                file_name = os.path.basename(file_path)
                
                # 更新当前文件显示标签
                if hasattr(self, 'current_file_label'):
                    # 检查文件是否正在处理中
                    index = self.file_list.index(file_path) if file_path in self.file_list else -1
                    total = len(self.file_list)
                    if index >= 0:
                        self.current_file_label.setText(f"当前文件: 查看 {file_name} [{index+1}/{total}]")
                    else:
                        self.current_file_label.setText(f"当前文件: {file_name}")
                    
                    # 更新当前文件进度条（如果有保存的进度）
                    if hasattr(self, 'process_thread') and self.process_thread:
                        with self.process_thread._progress_lock:
                            file_progress = self.process_thread._file_progress.get(file_path, 0)
                        self.current_file_progress.setValue(file_progress)
                
                # 更新字幕显示
                if hasattr(self, 'subtitle_file_combo'):
                    for i in range(self.subtitle_file_combo.count()):
                        if self.subtitle_file_combo.itemText(i) == file_name:
                            self.subtitle_file_combo.setCurrentIndex(i)
                            break
                
                # 单独配置模式下的处理
                if self.individual_config_radio.isChecked():
                    self.current_config_file_label.setText(f"配置文件: {file_name}")
                    self.current_config_file_label.setVisible(True)
                    self.file_selection_label.setVisible(False)
                    # 加载该文件的配置
                    self.loadConfigForFile(file_path)
                    return
        
        # 没有选中项时
        if self.individual_config_radio.isChecked():
            self.current_config_file_label.setText("请选择一个文件进行配置")
            self.current_config_file_label.setVisible(True)
            self.file_selection_label.setVisible(False)

    def viewAllConfigurations(self):
        """查看所有文件的配置 - 新增功能"""
        if not self.file_list:
            QMessageBox.information(self, "提示", "没有文件可以查看配置")
            return
        
        # 创建配置查看对话框
        config_dialog = QDialog(self)
        config_dialog.setWindowTitle("文件配置总览")
        config_dialog.setModal(True)
        config_dialog.resize(700, 500)
        
        layout = QVBoxLayout(config_dialog)
        
        # 标题
        title_label = QLabel(f"所有文件配置总览 (共 {len(self.file_list)} 个文件)")
        title_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #0078D7; margin-bottom: 10px;")
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        # 配置统计
        stats_label = QLabel()
        layout.addWidget(stats_label)
        
        # 表格显示
        table = QTableWidget()
        table.setColumnCount(7)
        table.setHorizontalHeaderLabels(["文件名", "转换类型", "发音人", "语速", "音量", "质量", "并发"])
        
        # 设置列宽
        table.setColumnWidth(0, 180)  # 文件名
        table.setColumnWidth(1, 100)  # 转换类型
        table.setColumnWidth(2, 120)  # 发音人
        table.setColumnWidth(3, 60)   # 语速
        table.setColumnWidth(4, 60)   # 音量
        table.setColumnWidth(5, 80)   # 质量
        table.setColumnWidth(6, 50)   # 并发
        
        # 填充数据
        table.setRowCount(len(self.file_list))
        config_stats = {}
        
        for i, file_path in enumerate(self.file_list):
            file_name = os.path.basename(file_path)
            
            # 获取文件配置
            if file_path in self.file_configs:
                config = self.file_configs[file_path]
            else:
                config = self.getDefaultConfig()
            
            conv_type = config['conversion_type']
            # 修复：配置结构是扁平的，不需要voice_params子对象
            voice_type = config.get('voice_type', 'xiaoyan')
            speed = config.get('speed', 100)
            volume = config.get('volume', 80)
            quality = config.get('quality', '高质量')
            concurrent_count = config.get('concurrent_count', 1)
            
            # 统计配置类型
            if conv_type in config_stats:
                config_stats[conv_type] += 1
            else:
                config_stats[conv_type] = 1
            
            # 设置表格内容
            table.setItem(i, 0, QTableWidgetItem(file_name))
            table.setItem(i, 1, QTableWidgetItem(conv_type))
            table.setItem(i, 2, QTableWidgetItem(voice_type))
            table.setItem(i, 3, QTableWidgetItem(f"{speed}%"))
            table.setItem(i, 4, QTableWidgetItem(f"{volume}%"))
            table.setItem(i, 5, QTableWidgetItem(quality))
            table.setItem(i, 6, QTableWidgetItem(str(concurrent_count)))
        
        # 更新统计信息
        stats_text = "配置统计: "
        for conv_type, count in config_stats.items():
            stats_text += f"{conv_type}({count}个) "
        stats_label.setText(stats_text)
        stats_label.setStyleSheet("color: #666; margin-bottom: 10px;")
        
        layout.addWidget(table)
        
        # 按钮
        button_layout = QHBoxLayout()
        
        export_btn = QPushButton("导出配置")
        export_btn.clicked.connect(lambda: self.exportAllConfigurations())
        
        import_btn = QPushButton("导入配置")
        import_btn.clicked.connect(lambda: self.importAllConfigurations())
        
        reset_all_btn = QPushButton("重置所有")
        reset_all_btn.clicked.connect(lambda: self.resetAllConfigurations())
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(config_dialog.accept)
        
        button_layout.addWidget(export_btn)
        button_layout.addWidget(import_btn)
        button_layout.addWidget(reset_all_btn)
        button_layout.addStretch()
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
        
        config_dialog.exec_()

    def exportAllConfigurations(self):
        """导出所有文件的配置"""
        if not self.file_configs:
            QMessageBox.information(self, "提示", "没有配置可以导出")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出批量配置", "batch_config.json", "JSON 文件 (*.json)"
        )
        
        if file_path:
            try:
                export_data = {
                    'file_list': self.file_list,
                    'file_configs': self.file_configs,
                    'export_time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'total_files': len(self.file_list)
                }
                
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(export_data, f, ensure_ascii=False, indent=2)
                
                QMessageBox.information(self, "成功", f"配置已导出到: {file_path}")
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导出配置失败: {str(e)}")

    def importAllConfigurations(self):
        """导入所有文件的配置"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "导入批量配置", "", "JSON 文件 (*.json)"
        )
        
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    import_data = json.load(f)
                
                if 'file_configs' not in import_data:
                    QMessageBox.warning(self, "错误", "无效的配置文件格式")
                    return
                
                imported_configs = import_data['file_configs']
                total_imported = 0
                
                # 只导入当前文件列表中存在的文件配置
                for file_path, config in imported_configs.items():
                    if file_path in self.file_list:
                        self.file_configs[file_path] = config
                        total_imported += 1
                
                QMessageBox.information(
                    self, "成功", 
                    f"已导入 {total_imported} 个文件的配置\n总配置数: {len(imported_configs)}"
                )
                
                # 刷新当前显示
                if self.individual_config_radio.isChecked():
                    self.updateConfigPanelForIndividual()
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"导入配置失败: {str(e)}")

    def resetAllConfigurations(self):
        """重置所有文件的配置"""
        if not self.file_list:
            QMessageBox.information(self, "提示", "没有文件可以重置")
            return
        
        reply = QMessageBox.question(
            self, "确认重置", 
            f"确定要重置所有 {len(self.file_list)} 个文件的配置为默认设置吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            default_config = self.getDefaultConfig()
            reset_count = 0
            
            for file_path in self.file_list:
                self.file_configs[file_path] = default_config.copy()
                reset_count += 1
            
            QMessageBox.information(self, "完成", f"已重置 {reset_count} 个文件的配置")
            
            # 刷新当前显示
            if self.individual_config_radio.isChecked():
                self.updateConfigPanelForIndividual()

    def onSubtitleFileChanged(self, file_name):
        """字幕文件选择改变时的处理"""
        if file_name == "请先添加文件..." or not file_name:
            self.original_subtitle_text.clear()
            self.converted_subtitle_text.clear()
            self.export_subtitle_btn.setEnabled(False)
            return
        
        # 查找对应的文件路径
        file_path = None
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            if os.path.basename(item.data(Qt.UserRole)) == file_name:
                file_path = item.data(Qt.UserRole)
                break
        
        if file_path and file_path in self.subtitle_data:
            # 显示该文件的字幕数据
            subtitle_info = self.subtitle_data[file_path]
            self.original_subtitle_text.setPlainText(subtitle_info.get('original', ''))
            self.converted_subtitle_text.setPlainText(subtitle_info.get('converted', ''))
            
            # 如果有字幕内容，启用导出按钮
            if subtitle_info.get('original') or subtitle_info.get('converted'):
                self.export_subtitle_btn.setEnabled(True)
            else:
                self.export_subtitle_btn.setEnabled(False)
        else:
            # 清空显示
            self.original_subtitle_text.clear()
            self.converted_subtitle_text.clear()
            self.export_subtitle_btn.setEnabled(False)
    
    def clearSubtitles(self):
        """清空当前选择文件的字幕"""
        current_file = self.subtitle_file_combo.currentText()
        if current_file == "请先添加文件..." or not current_file:
            return
        
        # 查找对应的文件路径
        file_path = None
        file_item = None
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            if os.path.basename(item.data(Qt.UserRole)) == current_file:
                file_path = item.data(Qt.UserRole)
                file_item = item
                break
        
        if file_path:
            # 清空字幕数据
            if file_path in self.subtitle_data:
                self.subtitle_data[file_path] = {'original': '', 'converted': ''}
            
            # 移除手动关联的字幕
            normalized_path = self.normalizePath(file_path)
            if normalized_path in self.manual_subtitles:
                self.manual_subtitles.pop(normalized_path, None)
                # 刷新文件项状态，移除[自带字幕]标记
                if file_item:
                    self.refreshFileItemSubtitleStatus(file_item)
            
            # 清空显示
            self.original_subtitle_text.clear()
            self.converted_subtitle_text.clear()
            self.export_subtitle_btn.setEnabled(False)
            
            self.addLog(f"已清空文件 {current_file} 的字幕数据")
    
    def exportCurrentSubtitle(self):
        """导出当前选择文件的字幕"""
        current_file = self.subtitle_file_combo.currentText()
        if current_file == "请先添加文件..." or not current_file:
            QMessageBox.warning(self, "警告", "请先选择要导出字幕的文件")
            return
        
        # 查找对应的文件路径
        file_path = None
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            if os.path.basename(item.data(Qt.UserRole)) == current_file:
                file_path = item.data(Qt.UserRole)
                break
        
        if not file_path or file_path not in self.subtitle_data:
            QMessageBox.warning(self, "警告", "找不到该文件的字幕数据")
            return
        
        subtitle_info = self.subtitle_data[file_path]
        
        # 确定要导出的字幕内容
        current_tab = self.subtitle_tabs.currentIndex()
        if current_tab == 0:  # 原始字幕
            content = subtitle_info.get('original', '')
            subtitle_type = "原始字幕"
        else:  # 转换后字幕
            content = subtitle_info.get('converted', '')
            subtitle_type = "转换后字幕"
        
        if not content.strip():
            QMessageBox.warning(self, "警告", f"该文件的{subtitle_type}为空，无法导出")
            return
        
        # 选择保存位置
        file_name = os.path.splitext(current_file)[0]
        default_name = f"{file_name}_{subtitle_type}.srt"
        
        save_path, _ = QFileDialog.getSaveFileName(
            self, "导出字幕文件", default_name, 
            "SRT字幕文件 (*.srt);;所有文件 (*)"
        )
        
        if save_path:
            try:
                with open(save_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                QMessageBox.information(self, "导出成功", f"字幕文件已保存到：\n{save_path}")
                self.addLog(f"已导出 {current_file} 的{subtitle_type}到：{save_path}")
            except Exception as e:
                QMessageBox.critical(self, "导出失败", f"保存字幕文件失败：\n{str(e)}")
    
    def updateSubtitleData(self, file_path, subtitle_type, content):
        """更新字幕数据"""
        if file_path not in self.subtitle_data:
            self.subtitle_data[file_path] = {'original': '', 'converted': ''}
        
        self.subtitle_data[file_path][subtitle_type] = content
        
        # 如果当前选择的文件是这个文件，则更新显示
        current_file = self.subtitle_file_combo.currentText()
        if current_file and current_file != "请先添加文件...":
            # 查找对应的文件路径
            selected_file_path = None
            for i in range(self.file_list_widget.count()):
                item = self.file_list_widget.item(i)
                if os.path.basename(item.data(Qt.UserRole)) == current_file:
                    selected_file_path = item.data(Qt.UserRole)
                    break
            
            if selected_file_path == file_path:
                # 更新显示
                if subtitle_type == 'original':
                    self.original_subtitle_text.setPlainText(content)
                elif subtitle_type == 'converted':
                    self.converted_subtitle_text.setPlainText(content)
                
                # 如果有字幕内容，启用导出按钮
                subtitle_info = self.subtitle_data[file_path]
                if subtitle_info.get('original') or subtitle_info.get('converted'):
                    self.export_subtitle_btn.setEnabled(True)
    
    def previewVoice(self, voice_type):
        """预览发音人语音"""
        try:
            # 获取当前配置的语音参数
            if voice_type == 'cn':
                voice_type_name = self.voice_combo_cn.currentText().split(' (')[0]
                sample_text = "这是一个中文语音试听样本。"
            else:
                voice_type_name = self.voice_combo_en.currentText().split(' (')[0]
                sample_text = "This is an English voice preview sample."

            # 获取当前语音参数
            speed = self.speed_slider.value()
            volume = self.volume_slider.value()
            quality = self.quality_combo.currentText()

            # 创建预览工作线程
            self.voice_preview_worker = VoicePreviewWorker(
                sample_text, voice_type_name, speed, volume, quality
            )

            # 连接信号
            self.voice_preview_worker.completed.connect(self.onVoicePreviewCompleted)
            self.voice_preview_worker.failed.connect(self.onVoicePreviewFailed)

            # 更新按钮状态
            if voice_type == 'cn':
                self.voice_preview_cn_btn.setEnabled(False)
                self.voice_preview_cn_btn.setText("生成中...")
            else:
                self.voice_preview_en_btn.setEnabled(False)
                self.voice_preview_en_btn.setText("生成中...")

            # 启动预览生成
            self.voice_preview_worker.start()

        except Exception as e:
            QMessageBox.warning(self, "试听失败", f"语音试听生成失败: {str(e)}")
            self.resetPreviewButtons()

    def onVoicePreviewCompleted(self, audio_path):
        """语音预览生成完成"""
        try:
            if QT_MULTIMEDIA_AVAILABLE and self.voice_preview_effect:
                # 使用Qt多媒体播放器
                self.voice_preview_effect.setSource(QUrl.fromLocalFile(audio_path))
                self.voice_preview_effect.play()
            else:
                # 使用系统默认播放器
                self.playAudioWithSystemPlayer(audio_path)

            # 清理临时文件
            if os.path.exists(audio_path):
                # 延迟删除，让音频播放完成
                QTimer.singleShot(5000, lambda: self.cleanupPreviewAudio(audio_path))

        except Exception as e:
            print(f"播放试听音频失败: {e}")
        finally:
            self.resetPreviewButtons()

    def playAudioWithSystemPlayer(self, audio_path):
        """使用系统默认播放器播放音频"""
        try:
            import platform
            import subprocess

            if platform.system() == 'Windows':
                # Windows: 使用系统默认程序打开音频文件
                os.startfile(audio_path)
            elif platform.system() == 'Darwin':  # macOS
                subprocess.run(['open', audio_path], check=True)
            else:  # Linux
                subprocess.run(['xdg-open', audio_path], check=True)

            print(f"✅ 使用系统播放器播放音频: {audio_path}")
        except Exception as e:
            print(f"❌ 使用系统播放器播放音频失败: {e}")
            QMessageBox.warning(self, "播放失败", f"无法播放音频文件: {audio_path}\n\n错误: {str(e)}")

    def onVoicePreviewFailed(self, error_msg):
        """语音预览生成失败"""
        QMessageBox.warning(self, "试听失败", f"语音试听生成失败: {error_msg}")
        self.resetPreviewButtons()

    def resetPreviewButtons(self):
        """重置预览按钮状态"""
        try:
            self.voice_preview_cn_btn.setEnabled(True)
            self.voice_preview_cn_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            self.voice_preview_en_btn.setEnabled(True)
            self.voice_preview_en_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        except:
            pass

    def cleanupPreviewAudio(self, audio_path):
        """清理预览音频文件"""
        try:
            if os.path.exists(audio_path):
                os.remove(audio_path)
        except Exception as e:
            print(f"清理预览音频失败: {e}")

    def clearVoiceCache(self):
        """清理所有语音试听缓存"""
        try:
            cache_pattern = os.path.join(tempfile.gettempdir(), "voice_cache_*.wav")
            import glob
            cache_files = glob.glob(cache_pattern)

            cleared_count = 0
            for cache_file in cache_files:
                try:
                    os.remove(cache_file)
                    cleared_count += 1
                except Exception as e:
                    print(f"清理缓存文件失败 {cache_file}: {e}")

            if cleared_count > 0:
                QMessageBox.information(self, "缓存清理完成", f"已清理 {cleared_count} 个语音试听缓存文件")
            else:
                QMessageBox.information(self, "缓存清理", "没有找到需要清理的缓存文件")

        except Exception as e:
            QMessageBox.warning(self, "缓存清理失败", f"清理缓存时出错: {str(e)}")

    def updateSubtitleFileList(self):
        """更新字幕文件选择列表"""
        current_selection = self.subtitle_file_combo.currentText()
        self.subtitle_file_combo.clear()

        if self.file_list_widget.count() == 0:
            self.subtitle_file_combo.addItem("请先添加文件...")
        else:
            # 添加所有文件到下拉列表
            for i in range(self.file_list_widget.count()):
                item = self.file_list_widget.item(i)
                file_name = os.path.basename(item.data(Qt.UserRole))
                self.subtitle_file_combo.addItem(file_name)

            # 尝试恢复之前的选择
            if current_selection and current_selection != "请先添加文件...":
                index = self.subtitle_file_combo.findText(current_selection)
                if index >= 0:
                    self.subtitle_file_combo.setCurrentIndex(index)

    # ============ 优化1: 详细进度显示方法 ============
    def updateFileProgress(self, file_name, stage, step, total_steps, status):
        """
        更新文件级别的详细进度
        file_name: 当前处理的文件名
        stage: 处理阶段（如"语音识别"）
        step: 当前步骤数
        total_steps: 总步骤数
        status: 状态描述
        """
        icon = STAGE_ICONS.get(stage, "📄")
        progress_text = f"{icon} {file_name} [{step}/{total_steps}] {status}"
        self.detailed_progress_label.setText(progress_text)
    
    def recordFailedFile(self, file_name, reason, step="未知"):
        """
        记录失败的文件信息
        file_name: 失败的文件名
        reason: 失败原因
        step: 失败所在的步骤
        """
        self.failed_files.append({
            'file': file_name,
            'reason': reason,
            'step': step
        })
        # 在日志中高亮显示失败信息
        self.log_text.append(f"<b style='color:red;'>❌ {file_name} 失败</b>: {reason} (步骤: {step})<br/>")
    
    def showFailedSummary(self):
        """处理完成后显示失败文件摘要"""
        if self.failed_files:
            summary = f"\n{'='*50}\n"
            summary += f"失败文件摘要 ({len(self.failed_files)}个):\n"
            summary += f"{'='*50}\n"
            for idx, fail in enumerate(self.failed_files, 1):
                summary += f"{idx}. {fail['file']}\n"
                summary += f"   原因: {fail['reason']}\n"
                summary += f"   失败步骤: {fail['step']}\n"
                summary += "-" * 50 + "\n"
            summary += f"{'='*50}\n"
            self.log_text.append(f"<pre style='color:red;'>{summary}</pre>")
    
    # ============ 优化2: 准确进度计算方法 ============
    def calculateProgress(self, current_step, sub_progress=0):
        """
        根据步骤权重计算真实进度
        current_step: 当前步骤名称（如"语音识别"）
        sub_progress: 当前步骤内的子进度（0-100）
        return: 计算后的总进度（0-100）
        """
        # 定义步骤顺序
        step_order = ["提取音频", "语音识别", "翻译", "语音合成", "字幕嵌入"]
        
        # 计算已完成步骤的权重总和
        completed_weight = 0
        for step in step_order:
            if step == current_step:
                break
            completed_weight += STEP_WEIGHTS.get(step, 0)
        
        # 当前步骤的权重贡献
        current_weight = STEP_WEIGHTS.get(current_step, 0) * (sub_progress / 100.0)
        
        return int(completed_weight + current_weight)
    
    def estimateRemainingTime(self):
        """
        预估剩余时间
        return: 格式化的时间字符串（如"预计剩余: 3分25秒"）
        """
        if not self.start_time or self.completed_count == 0:
            return ""
        
        elapsed = time.time() - self.start_time
        total = len(self.file_list)
        
        if self.completed_count > 0 and self.completed_count < total:
            # 计算平均每个文件的处理时间
            avg_time = elapsed / self.completed_count
            # 计算剩余文件需要的时间
            remaining = (total - self.completed_count) * avg_time
            minutes = int(remaining // 60)
            seconds = int(remaining % 60)
            return f"⏱️ 预计剩余: {minutes}分{seconds}秒"
        
        return ""
    
    # ============ 优化7: 处理速度显示和心跳控制 ============
    def showProcessingSpeed(self):
        """显示处理速度和进度统计"""
        if self.completed_count > 0 and self.start_time:
            elapsed = time.time() - self.start_time
            total = len(self.file_list)
            
            # 计算平均处理时间
            avg_time = elapsed / self.completed_count
            
            # 格式化速度信息
            speed_text = f"📊 速度: {avg_time/60:.1f}分钟/个 | 已完成 {self.completed_count}/{total}"
            
            # 更新到详细进度标签
            current_detail = self.detailed_progress_label.text()
            # 如果当前详细进度不包含速度信息，则添加
            if "📊" not in current_detail:
                self.detailed_progress_label.setText(f"{current_detail}\n{speed_text}")
    
    def startHeartbeat(self):
        """启动心跳动画"""
        if self.heartbeat_worker is None or not self.heartbeat_worker.isRunning():
            self.heartbeat_worker = HeartbeatWorker()
            # 连接心跳信号到状态标签
            self.heartbeat_worker.tick.connect(self.updateHeartbeat)
            self.heartbeat_worker.start()
            print("💓 心跳动画已启动")
    
    def stopHeartbeat(self):
        """停止心跳动画"""
        if self.heartbeat_worker and self.heartbeat_worker.isRunning():
            self.heartbeat_worker.stop()
            self.heartbeat_worker.wait()
            self.heartbeat_worker = None
            print("💓 心跳动画已停止")
    
    def updateHeartbeat(self, message):
        """更新心跳动画到状态标签"""
        # 更新状态标签显示心跳动画
        current_status = self.status_label.text()
        # 如果当前状态不包含"等待"或"完成"，则添加心跳动画
        if "等待" not in current_status and "完成" not in current_status and "失败" not in current_status:
            base_status = current_status.split("...")[0] if "..." in current_status else current_status
            self.status_label.setText(f"{base_status}{message}")

    # ============ 字幕审核相关方法 ============
    
    def onReviewRequested(self, file_path, subtitle_file, subtitle_content):
        """处理字幕审核请求"""
        try:
            file_name = os.path.basename(file_path)
            print(f"📝 收到审核请求: {file_name}")
            
            # 存储待审核内容
            self.pending_review_files[file_path] = {
                'subtitle_file': subtitle_file,
                'content': subtitle_content
            }
            
            # 更新字幕展示区域
            self.updateSubtitleData(file_path, 'original', subtitle_content)
            
            # 高亮显示待审核文件（黄色背景）
            self._highlightPendingReviewFile(file_path)
            
            # 切换到该文件的字幕显示
            for i in range(self.subtitle_file_combo.count()):
                if self.subtitle_file_combo.itemText(i) == file_name:
                    self.subtitle_file_combo.setCurrentIndex(i)
                    break
            
            # 显示审核确认按钮
            self.confirm_review_btn.setVisible(True)
            
            # 设置字幕编辑区域为可编辑并高亮
            self.original_subtitle_text.setReadOnly(False)
            self.original_subtitle_text.setStyleSheet("""
                QTextEdit {
                    border: 2px solid #FFC107;
                    border-radius: 4px;
                    background-color: #FFFDE7;
                    font-family: 'Consolas', 'Monaco', monospace;
                    font-size: 10px;
                    padding: 5px;
                }
            """)
            
            # 日志提示
            self.addLog(f"⏸️ 等待审核: {file_name} 的字幕已生成，请检查后点击「确认并继续」")
            
        except Exception as e:
            print(f"处理审核请求失败: {e}")
            import traceback
            traceback.print_exc()
    
    def _highlightPendingReviewFile(self, file_path):
        """高亮显示待审核的文件"""
        file_name = os.path.basename(file_path)
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            if item.data(Qt.UserRole) == file_path:
                item.setBackground(QColor("#FFF9C4"))  # 淡黄色
                # 保存原始文本以便后续恢复
                if not item.data(Qt.UserRole + 1):  # 如果没有保存过原始文本
                    item.setData(Qt.UserRole + 1, item.text())
                item.setText(f"⏸️ {file_name} [待审核]")
                break
    
    def _clearFileHighlight(self, file_path):
        """清除文件的高亮状态"""
        file_name = os.path.basename(file_path)
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            if item.data(Qt.UserRole) == file_path:
                item.setBackground(QColor("transparent"))
                # 恢复原始文本
                original_text = item.data(Qt.UserRole + 1)
                if original_text:
                    item.setText(original_text)
                else:
                    item.setText(file_name)
                break
    
    def _getFilePathFromName(self, file_name):
        """根据文件名获取完整路径"""
        # 处理可能包含 [待审核] 标记的文件名
        clean_name = file_name.replace("⏸️ ", "").replace(" [待审核]", "")
        
        for i in range(self.file_list_widget.count()):
            item = self.file_list_widget.item(i)
            item_path = item.data(Qt.UserRole)
            if os.path.basename(item_path) == clean_name:
                return item_path
        return None
    
    def _confirmCurrentReview(self):
        """确认当前文件的字幕并继续处理"""
        try:
            current_file = self.subtitle_file_combo.currentText()
            if not current_file or current_file == "请先添加文件...":
                QMessageBox.warning(self, "提示", "请先选择要确认的文件")
                return
            
            # 查找完整路径
            file_path = self._getFilePathFromName(current_file)
            if not file_path:
                QMessageBox.warning(self, "错误", "找不到对应的文件路径")
                return
            
            # 检查是否是待审核文件
            if file_path not in self.pending_review_files:
                QMessageBox.information(self, "提示", "该文件不在待审核列表中")
                return
            
            # 获取当前编辑框中的内容
            edited_content = self.original_subtitle_text.toPlainText()
            
            # 通知处理线程继续
            if self.process_thread:
                self.process_thread.continue_file_review(file_path, edited_content)
            
            # 移除待审核状态
            self.pending_review_files.pop(file_path, None)
            self._clearFileHighlight(file_path)
            
            # 只有当没有其他待审核文件时，才恢复字幕编辑区域样式和隐藏按钮
            if not self.pending_review_files:
                self.original_subtitle_text.setStyleSheet("""
                    QTextEdit {
                        border: 1px solid #ddd;
                        border-radius: 4px;
                        background-color: #fafafa;
                        font-family: 'Consolas', 'Monaco', monospace;
                        font-size: 10px;
                        padding: 5px;
                    }
                """)
                self.confirm_review_btn.setVisible(False)
                self.original_subtitle_text.setReadOnly(True)
            else:
                # 还有其他待审核文件，检查当前显示的是否是待审核文件
                # 切换到下一个待审核文件
                next_pending = next(iter(self.pending_review_files.keys()), None)
                if next_pending:
                    next_file_name = os.path.basename(next_pending)
                    for i in range(self.subtitle_file_combo.count()):
                        if self.subtitle_file_combo.itemText(i) == next_file_name:
                            self.subtitle_file_combo.setCurrentIndex(i)
                            # 保持高亮样式
                            self.original_subtitle_text.setStyleSheet("""
                                QTextEdit {
                                    border: 2px solid #FFC107;
                                    border-radius: 4px;
                                    background-color: #FFFDE7;
                                    font-family: 'Consolas', 'Monaco', monospace;
                                    font-size: 10px;
                                    padding: 5px;
                                }
                            """)
                            break
            
            file_name = os.path.basename(file_path)
            self.addLog(f"✅ 已确认: {file_name} 的字幕，继续处理")
            
        except Exception as e:
            print(f"确认审核失败: {e}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "错误", f"确认审核失败: {str(e)}")

def show_batch_dialog(parent=None):
    """显示批量处理对话框"""
    dialog = BatchProcessDialog(parent)
    
    # 如果父窗口是主界面，连接配置更新信号
    if parent and hasattr(parent, 'onConfigUpdated'):
        # 当主界面配置更新时，通知批量处理对话框重新加载配置
        def on_main_config_updated():
            if hasattr(dialog, 'reloadConfigFromMainInterface'):
                success = dialog.reloadConfigFromMainInterface()
                if success:
                    print("✅ 批量处理对话框已同步主界面配置")
        
        # 连接主界面的配置更新信号（如果有的话）
        # 这个连接会在主界面的設置對話框發出信號時觸發
        try:
            # 这里我们会在enhanced_UI.py中处理信号连接
            dialog._config_update_callback = on_main_config_updated
        except Exception as e:
            print(f"配置同步连接失败: {e}")
    
    dialog.exec_()

if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)

    # 设置应用信息
    app.setApplicationName("批量视频处理工具")
    app.setApplicationVersion("1.0")

    dialog = BatchProcessDialog()
    dialog.show()
    sys.exit(app.exec_())
