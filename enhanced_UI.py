# -*- coding: utf-8 -*-
"""
增强版语音替换工具UI v1.0 (UI优化版)
- 现代化视觉设计与布局
- 完整的文件拖拽支持
- 优雅的线程停止机制
- 样式与逻辑分离
- 自由缩放功能
- 增强的滑块控件
- 图标支持
"""

import sys
import os
import json
import time
import threading
import subprocess
from pathlib import Path

# 设置控制台编码为UTF-8，解决中文乱码问题
if sys.platform.startswith('win'):
    import locale
    try:
        # 尝试设置控制台编码
        os.system('chcp 65001 > nul')
        # 设置Python的默认编码
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8')
    except Exception as e:
        print(f"设置编码时出错: {e}")

from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *
# 语音试听功能依赖检查
try:
    from PyQt5.QtMultimedia import QSoundEffect
    from PyQt5.QtCore import QUrl
    QT_MULTIMEDIA_AVAILABLE = True
except ImportError:
    QT_MULTIMEDIA_AVAILABLE = False
    print("⚠️ PyQt5.QtMultimedia 不可用，将使用系统默认音频播放器")

# 导入原有功能模块
import addNewSound
import video_to_txt
import unified_speech_synthesis
import generateWav
import batch_processor
import app_icon

# --- 统一路径管理器 ---
class SubtitlePathManager:
    """统一的字幕路径管理器 - 确保所有字幕相关路径的一致性"""
    
    def __init__(self, base_path, video_filename=None):
        self.base_path = os.path.abspath(base_path).replace('\\', '/')
        self.temp_files = []  # 跟踪临时文件
        
        # 生成唯一的文件前缀，避免批量处理时的文件名冲突
        if video_filename:
            # 使用视频文件名作为前缀
            self.file_prefix = os.path.splitext(os.path.basename(video_filename))[0]
        else:
            # 使用时间戳作为后备方案
            import time
            self.file_prefix = f"video_{int(time.time())}"
        
        # 清理文件前缀，移除特殊字符
        import re
        self.file_prefix = re.sub(r'[^\w\-_]', '_', self.file_prefix)
        
    def get_original_subtitle_path(self):
        """获取原始字幕文件路径"""
        return os.path.normpath(os.path.join(self.base_path, f'{self.file_prefix}_subtitle.srt')).replace('\\', '/')
    
    def get_translated_subtitle_path(self, conversion_suffix):
        """获取翻译后字幕文件路径"""
        return os.path.normpath(os.path.join(self.base_path, f'{self.file_prefix}_subtitle_{conversion_suffix}.srt')).replace('\\', '/')
    
    def get_audio_path(self):
        """获取提取的音频文件路径"""
        return os.path.normpath(os.path.join(self.base_path, f'{self.file_prefix}_extractedAudio.wav')).replace('\\', '/')
    
    def get_video_without_audio_path(self):
        """获取无声视频文件路径"""
        return os.path.normpath(os.path.join(self.base_path, f'{self.file_prefix}_videoWithoutAudio.mp4')).replace('\\', '/')
    
    def get_output_video_path(self, base_name, conversion_suffix):
        """获取输出视频文件路径"""
        name, ext = os.path.splitext(base_name)
        return os.path.normpath(os.path.join(self.base_path, f"{name}_{conversion_suffix}{ext}")).replace('\\', '/')
    
    def get_temp_file_path(self, filename):
        """获取临时文件路径并跟踪"""
        # 为临时文件也添加前缀
        base_name, ext = os.path.splitext(filename)
        temp_filename = f"{self.file_prefix}_{base_name}{ext}"
        temp_path = os.path.normpath(os.path.join(self.base_path, temp_filename)).replace('\\', '/')
        self.temp_files.append(temp_path)
        return temp_path
    
    def get_extracted_audio_filename(self):
        """获取提取音频的文件名"""
        return f'{self.file_prefix}_extractedAudio.wav'
    
    def get_original_subtitle_filename(self):
        """获取原始字幕的文件名"""
        return f'{self.file_prefix}_subtitle.srt'
    
    def get_silent_video_filename(self):
        """获取无声视频的文件名"""
        return f'{self.file_prefix}_videoWithoutAudio.mp4'
    
    def ensure_directory_exists(self):
        """确保基础目录存在"""
        try:
            os.makedirs(self.base_path, exist_ok=True)
            return True
        except Exception as e:
            print(f"创建目录失败 {self.base_path}: {e}")
            return False
    
    def validate_file_exists(self, file_path, file_description="文件"):
        """验证文件是否存在"""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"{file_description}不存在: {file_path}")
        return True
    
    def cleanup_temp_files(self):
        """清理所有临时文件"""
        cleaned_count = 0
        for temp_file in self.temp_files:
            try:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
                    cleaned_count += 1
                    print(f"已清理临时文件: {temp_file}")
            except Exception as e:
                print(f"清理临时文件失败 {temp_file}: {e}")
        
        self.temp_files.clear()
        print(f"临时文件清理完成，共清理 {cleaned_count} 个文件")
    
    def get_file_info(self, file_path):
        """获取文件信息"""
        try:
            if os.path.exists(file_path):
                size = os.path.getsize(file_path)
                return {
                    'exists': True,
                    'size': size,
                    'size_mb': size / (1024 * 1024),
                    'path': file_path
                }
            else:
                return {'exists': False, 'path': file_path}
        except Exception as e:
            return {'exists': False, 'error': str(e), 'path': file_path}
    
    def cleanup_intermediate_files(self, conversion_suffix, keep_final_video=True, keep_final_srt=True):
        """
        清理中间文件，只保留最终的MP4和SRT
        
        Args:
            conversion_suffix: 转换后缀，如 'en_to_cn'
            keep_final_video: 是否保留最终视频 (默认True)
            keep_final_srt: 是否保留最终字幕 (默认True)
        
        删除的文件:
            - {prefix}_extractedAudio.wav (提取的音频)
            - {prefix}_videoWithoutAudio.mp4 (无声视频)
            - {prefix}_subtitle.srt (原始字幕，如果有翻译字幕)
            - {prefix}_{conversion_suffix}_{conversion_suffix}_bilingual.srt (重复后缀的双语字幕)
        
        保留的文件:
            - {prefix}_{conversion_suffix}.mp4 (最终视频)
            - {prefix}_subtitle_{conversion_suffix}.srt (最终字幕)
        """
        import os
        
        cleaned_count = 0
        failed_files = []
        
        # 需要删除的中间文件列表（使用相对路径构建）
        files_to_delete = [
            f'{self.file_prefix}_extractedAudio.wav',           # 提取的音频
            f'{self.file_prefix}_videoWithoutAudio.mp4',        # 无声视频
        ]
        
        # 如果有翻译字幕，删除原始字幕（因为最终字幕已包含翻译）
        if conversion_suffix:
            # 删除双语字幕文件（带重复后缀的）
            files_to_delete.append(f'{self.file_prefix}_{conversion_suffix}_{conversion_suffix}_bilingual.srt')
            
            # 可选：保留或删除原始字幕
            # files_to_delete.append(f'{self.file_prefix}_subtitle.srt')
        
        print(f"🧹 开始清理中间文件...")
        print(f"   基础路径: {self.base_path}")
        print(f"   文件前缀: {self.file_prefix}")
        
        for filename in files_to_delete:
            file_path = os.path.join(self.base_path, filename)
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    cleaned_count += 1
                    print(f"   ✅ 已删除: {filename}")
                else:
                    print(f"   ⏭️ 跳过(不存在): {filename}")
            except Exception as e:
                failed_files.append((filename, str(e)))
                print(f"   ❌ 删除失败: {filename} - {e}")
        
        # 报告保留的最终文件
        if keep_final_video and conversion_suffix:
            final_video = f'{self.file_prefix}_{conversion_suffix}.mp4'
            final_video_path = os.path.join(self.base_path, final_video)
            if os.path.exists(final_video_path):
                print(f"   📁 保留最终视频: {final_video}")
        
        if keep_final_srt and conversion_suffix:
            final_srt = f'{self.file_prefix}_subtitle_{conversion_suffix}.srt'
            final_srt_path = os.path.join(self.base_path, final_srt)
            if os.path.exists(final_srt_path):
                print(f"   📁 保留最终字幕: {final_srt}")
        
        print(f"🧹 中间文件清理完成，共删除 {cleaned_count} 个文件")
        
        if failed_files:
            print(f"⚠️ 有 {len(failed_files)} 个文件删除失败")
        
        return {
            'cleaned_count': cleaned_count,
            'failed_files': failed_files
        }

# --- 增强的文件操作工具类 ---
class FileOperationHelper:
    """文件操作辅助类 - 增强错误处理和编码支持"""
    
    @staticmethod
    def read_subtitle_file(file_path):
        """安全读取字幕文件，支持多种编码"""
        encodings = ['utf-8', 'gbk', 'windows-1252', 'latin-1']
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                print(f"成功使用 {encoding} 编码读取字幕文件: {file_path}")
                return content, encoding
            except UnicodeDecodeError:
                continue
            except Exception as e:
                print(f"读取文件时出错 ({encoding}): {e}")
                continue
        
        raise Exception(f"无法读取字幕文件 {file_path}，尝试了所有编码格式: {encodings}")
    
    @staticmethod
    def write_subtitle_file(file_path, content, encoding='utf-8'):
        """安全写入字幕文件"""
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            
            with open(file_path, 'w', encoding=encoding) as f:
                f.write(content)
            print(f"成功写入字幕文件: {file_path}")
            return True
        except Exception as e:
            print(f"写入字幕文件失败 {file_path}: {e}")
            return False
    
    @staticmethod
    def safe_file_operation(operation, *args, **kwargs):
        """安全的文件操作包装器"""
        try:
            return operation(*args, **kwargs)
        except FileNotFoundError as e:
            print(f"文件未找到: {e}")
            raise
        except PermissionError as e:
            print(f"权限错误: {e}")
            raise
        except Exception as e:
            print(f"文件操作失败: {e}")
            raise

# --- 自定义增强滑块组件 ---
class EnhancedSlider(QWidget):
    """增强的滑块组件，支持箭头调节和双击输入"""
    valueChanged = pyqtSignal(int)
    
    def __init__(self, minimum=0, maximum=100, value=50, step=5, suffix="%", parent=None):
        super().__init__(parent)
        self.minimum = minimum
        self.maximum = maximum
        self.step = step
        self.suffix = suffix
        self.current_value = value
        
        self.setupUI()
        
    def setupUI(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        
        # 减少按钮
        self.decrease_btn = QPushButton()
        self.decrease_btn.setIcon(self.style().standardIcon(QStyle.SP_ArrowLeft))
        self.decrease_btn.setFixedSize(24, 24)
        self.decrease_btn.setToolTip(f"减少 {self.step}{self.suffix}")
        self.decrease_btn.clicked.connect(self.decreaseValue)
        
        # 滑块
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(self.minimum, self.maximum)
        self.slider.setValue(self.current_value)
        self.slider.valueChanged.connect(self.onSliderChanged)
        
        # 增加按钮
        self.increase_btn = QPushButton()
        self.increase_btn.setIcon(self.style().standardIcon(QStyle.SP_ArrowRight))
        self.increase_btn.setFixedSize(24, 24)
        self.increase_btn.setToolTip(f"增加 {self.step}{self.suffix}")
        self.increase_btn.clicked.connect(self.increaseValue)
        
        # 数值标签（支持双击输入）
        self.value_label = QLabel(f"{self.current_value}{self.suffix}")
        self.value_label.setFixedWidth(50)
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setStyleSheet("font-weight: bold; color: #0078D7; font-size: 12px;")
        self.value_label.setToolTip("双击输入自定义数值")
        
        # 安装事件过滤器以支持双击
        self.value_label.installEventFilter(self)
        
        layout.addWidget(self.decrease_btn)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.increase_btn)
        layout.addWidget(self.value_label)
        
    def eventFilter(self, obj, event):
        if obj == self.value_label and event.type() == QEvent.MouseButtonDblClick:
            self.openInputDialog()
            return True
        return super().eventFilter(obj, event)
    
    def openInputDialog(self):
        """打开输入对话框"""
        value, ok = QInputDialog.getInt(
            self, "输入数值", 
            f"请输入数值 ({self.minimum}-{self.maximum}):", 
            self.current_value, self.minimum, self.maximum
        )
        if ok:
            self.setValue(value)
    
    def decreaseValue(self):
        new_value = max(self.minimum, self.current_value - self.step)
        self.setValue(new_value)
    
    def increaseValue(self):
        new_value = min(self.maximum, self.current_value + self.step)
        self.setValue(new_value)
    
    def onSliderChanged(self, value):
        self.setValue(value)
    
    def setValue(self, value):
        value = max(self.minimum, min(self.maximum, value))
        self.current_value = value
        self.slider.setValue(value)
        self.value_label.setText(f"{value}{self.suffix}")
        self.valueChanged.emit(value)
    
    def value(self):
        return self.current_value

# --- 缩放管理器 ---
class ZoomManager(QObject):
    """UI缩放管理器 - 全面缩放实现"""
    zoomChanged = pyqtSignal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.zoom_factor = 1.0
        self.min_zoom = 0.8
        self.max_zoom = 1.4
        self.base_font_size = 9
        
    def setZoom(self, factor):
        """设置缩放因子"""
        factor = max(self.min_zoom, min(self.max_zoom, factor))
        if abs(factor - self.zoom_factor) > 0.01:
            self.zoom_factor = factor
            self.zoomChanged.emit(factor)
    
    def zoomIn(self):
        """放大"""
        new_factor = min(self.max_zoom, self.zoom_factor + 0.1)
        self.setZoom(new_factor)
    
    def zoomOut(self):
        """缩小"""
        new_factor = max(self.min_zoom, self.zoom_factor - 0.1)
        self.setZoom(new_factor)
    
    def resetZoom(self):
        """重置缩放"""
        self.setZoom(1.0)
    
    def getZoom(self):
        return self.zoom_factor

# --- NEW: 自定义文件输入组件，增强UX ---
class FileInputWidget(QWidget):
    """一个支持拖拽和点击选择文件的自定义组件"""
    pathChanged = pyqtSignal(str)

    def __init__(self, description="拖拽视频文件至此，或点击浏览"):
        super().__init__()
        self.setAcceptDrops(True)
        self.description = description
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # 添加图标和文本的容器
        content_layout = QHBoxLayout()
        
        # 添加文件图标 - 使用简单的文件图标
        icon_label = QLabel()
        file_icon = self.style().standardIcon(QStyle.SP_FileIcon)
        icon_label.setPixmap(file_icon.pixmap(32, 32))
        icon_label.setAlignment(Qt.AlignCenter)
        
        self.path_label = QLabel(self.description)
        self.path_label.setAlignment(Qt.AlignCenter)
        self.path_label.setObjectName("dropAreaLabel")
        
        content_layout.addWidget(icon_label)
        content_layout.addWidget(self.path_label, 1)
        
        layout.addLayout(content_layout)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls() and len(event.mimeData().urls()) == 1:
            event.acceptProposedAction()
            self.path_label.setText("📥 可以松开鼠标了...")
            # 设置拖拽激活状态样式
            self.path_label.setProperty("drag-state", "active")
            self.path_label.style().polish(self.path_label)
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent):
        self.path_label.setText(self.description)
        # 移除拖拽状态样式
        self.path_label.setProperty("drag-state", "")
        self.path_label.style().polish(self.path_label)

    def dropEvent(self, event: QDropEvent):
        url = event.mimeData().urls()[0]
        path = url.toLocalFile()
        if os.path.isfile(path):
            self.set_path(path)
        self.path_label.setText(self.description)
        # 移除拖拽状态样式
        self.path_label.setProperty("drag-state", "")
        self.path_label.style().polish(self.path_label)

    def mousePressEvent(self, event: QMouseEvent):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "", 
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv);;所有文件 (*)"
        )
        if file_path:
            self.set_path(file_path)

    def set_path(self, path):
        self.path_label.setText(os.path.basename(path))
        self.pathChanged.emit(path)

class VideoPreviewDialog(QDialog):
    """视频预览对话框"""
    def __init__(self, video_path, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.setupUI()
        self.loadVideoInfo()
    
    def setupUI(self):
        self.setWindowTitle("视频预览")
        self.setModal(True)
        self.resize(550, 450)  # 从600x500调整为550x450
        
        layout = QVBoxLayout(self)
        
        # 视频信息显示
        info_group = QGroupBox("视频信息")
        info_layout = QFormLayout(info_group)
        
        self.file_name_label = QLabel()
        self.duration_label = QLabel()
        self.size_label = QLabel()
        self.resolution_label = QLabel()
        self.fps_label = QLabel()
        
        info_layout.addRow("文件名:", self.file_name_label)
        info_layout.addRow("时长:", self.duration_label)
        info_layout.addRow("文件大小:", self.size_label)
        info_layout.addRow("分辨率:", self.resolution_label)
        info_layout.addRow("帧率:", self.fps_label)
        
        # 音频信息
        audio_group = QGroupBox("音频信息")
        audio_layout = QFormLayout(audio_group)
        
        self.audio_codec_label = QLabel()
        self.sample_rate_label = QLabel()
        self.channels_label = QLabel()
        
        audio_layout.addRow("音频编码:", self.audio_codec_label)
        audio_layout.addRow("采样率:", self.sample_rate_label)
        audio_layout.addRow("声道数:", self.channels_label)
        
        # 预览区域
        preview_group = QGroupBox("预览选项")
        preview_layout = QVBoxLayout(preview_group)
        
        preview_text = QLabel("当前选择的转换设置:")
        self.preview_info = QLabel()
        self.preview_info.setWordWrap(True)
        self.preview_info.setStyleSheet("padding: 10px; border: 1px solid #ccc; border-radius: 4px; background: #f8f9fa;")
        
        # 按钮
        btn_layout = QHBoxLayout()
        self.open_btn = QPushButton("在文件管理器中打开")
        self.close_btn = QPushButton("关闭")
        
        self.open_btn.clicked.connect(self.openInExplorer)
        self.close_btn.clicked.connect(self.accept)
        
        btn_layout.addWidget(self.open_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.close_btn)
        
        preview_layout.addWidget(preview_text)
        preview_layout.addWidget(self.preview_info)
        
        layout.addWidget(info_group)
        layout.addWidget(audio_group)
        layout.addWidget(preview_group)
        layout.addLayout(btn_layout)
    
    def loadVideoInfo(self):
        """加载视频信息 - 修复依赖问题"""
        try:
            import os
            
            # 基本文件信息
            file_name = os.path.basename(self.video_path)
            file_size = os.path.getsize(self.video_path)
            size_mb = file_size / (1024 * 1024)
            
            self.file_name_label.setText(file_name)
            self.size_label.setText(f"{size_mb:.1f} MB")
            
            # 方法1：尝试使用FFprobe（更可靠）
            try:
                import subprocess
                import json
                
                cmd = [
                    'ffprobe', '-v', 'quiet', '-print_format', 'json', 
                    '-show_format', '-show_streams', self.video_path
                ]
                
                # 修复编码问题：使用bytes模式并处理编码
                result = subprocess.run(
                    cmd, 
                    capture_output=True, 
                    text=False,  # 使用bytes模式
                    timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                )
                
                if result.returncode == 0 and result.stdout:
                    # 处理编码问题
                    try:
                        stdout_text = result.stdout.decode('utf-8')
                    except UnicodeDecodeError:
                        try:
                            stdout_text = result.stdout.decode('gbk')
                        except UnicodeDecodeError:
                            stdout_text = result.stdout.decode('utf-8', errors='ignore')
                    
                    data = json.loads(stdout_text)
                    
                    # 查找视频流
                    video_stream = None
                    audio_stream = None
                    
                    for stream in data.get('streams', []):
                        if stream.get('codec_type') == 'video' and video_stream is None:
                            video_stream = stream
                        elif stream.get('codec_type') == 'audio' and audio_stream is None:
                            audio_stream = stream
                    
                    if video_stream:
                        # 视频信息
                        duration = float(data.get('format', {}).get('duration', 0))
                        fps = video_stream.get('r_frame_rate', '0/1')
                        if '/' in fps:
                            num, den = fps.split('/')
                            fps = float(num) / float(den) if float(den) != 0 else 0
                        
                        width = video_stream.get('width', 0)
                        height = video_stream.get('height', 0)
                        
                        minutes = int(duration // 60)
                        seconds = int(duration % 60)
                        self.duration_label.setText(f"{minutes}:{seconds:02d}")
                        self.resolution_label.setText(f"{width}x{height}")
                        self.fps_label.setText(f"{fps:.1f} FPS" if fps > 0 else "未知")
                        
                        # 音频信息
                        if audio_stream:
                            sample_rate = audio_stream.get('sample_rate', '未知')
                            channels = audio_stream.get('channels', '未知')
                            codec_name = audio_stream.get('codec_name', '未知')
                            
                            self.sample_rate_label.setText(f"{sample_rate} Hz" if sample_rate != '未知' else sample_rate)
                            self.channels_label.setText(f"{channels} 声道" if channels != '未知' else channels)
                            self.audio_codec_label.setText(codec_name.upper())
                        else:
                            self.sample_rate_label.setText("无音频轨道")
                            self.channels_label.setText("无音频轨道")
                            self.audio_codec_label.setText("无音频轨道")
                        
                        video_info_success = True
                        print("✅ 使用FFprobe成功获取视频信息")
                        
            except Exception as ffprobe_error:
                print(f"⚠️ FFprobe获取视频信息失败: {ffprobe_error}")
                
            # 获取父窗口的转换设置
            if hasattr(self.parent(), 'conversion_combo'):
                conversion_type = self.parent().conversion_combo.currentText()
                
                # 根据转换类型选择正确的语音选择器
                if conversion_type in ["中文转英文", "英文转英文"]:
                    voice_type = self.parent().voice_combo_en.currentText().split(' (')[0]
                else:
                    voice_type = self.parent().voice_combo_cn.currentText().split(' (')[0]
                    
                speed = self.parent().speed_slider.value()
                volume = self.parent().volume_slider.value()
                quality = self.parent().quality_combo.currentText()
                
                # 获取预计时间
                estimated_time = self.parent().calculateEstimatedTime()
                
                preview_text = f"""
转换类型: {conversion_type}
发音人: {voice_type}
语速: {speed}%
音量: {volume}%
输出质量: {quality}

预计处理时间: {estimated_time}
                """.strip()
                self.preview_info.setText(preview_text)
            
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法读取视频基本信息: {str(e)}\n\n请确保：\n1. 文件路径正确且文件存在\n2. 文件格式受支持\n3. 文件未被其他程序占用")
    
    def openInExplorer(self):
        """在文件管理器中打开文件"""
        try:
            import os
            import subprocess
            import platform
            
            if platform.system() == "Windows":
                subprocess.run(f'explorer /select,"{self.video_path}"', shell=True)
            elif platform.system() == "Darwin":  # macOS
                subprocess.run(["open", "-R", self.video_path])
            else:  # Linux
                subprocess.run(["xdg-open", os.path.dirname(self.video_path)])
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法打开文件管理器: {str(e)}")


class SettingsDialog(QDialog):
    """设置对话框 (代码结构优化)"""
    # 添加配置更新信号
    configUpdated = pyqtSignal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setupUi()
        self.loadSettings()
    
    def extractDefaultConfigs(self):
        """从项目文件中提取默认API配置"""
        default_configs = {
            # 语音转写API配置
            'xunfei_appid': 'c9f38a98',  # 来自video_to_txt.py
            'xunfei_apikey': '5cc4877fa4b7d173d8f1c085e50a4788',  # 来自其他模块
            'xunfei_apisecret': 'a8b81c43d2528e7edcd6a826ec31ee19',  # 来自video_to_txt.py
            # 语音合成TTS API配置（来自unified_speech_synthesis.py）
            'xunfei_tts_appid': 'dece0a1f',  # 来自unified_speech_synthesis.py
            'xunfei_tts_apikey': '5cc4877fa4b7d173d8f1c085e50a4788',  # 来自unified_speech_synthesis.py
            'xunfei_tts_apisecret': 'Y2I4YTUxMDljZjk2YzAwZGMzNTgwYTNl',  # 来自unified_speech_synthesis.py
            # 百度翻译API配置
            'baidu_appid': '20240510002047252',  # 来自Baidu_Text_transAPI.py
            'baidu_appkey': 'kTWYriLuEEEKr0BE70d1',  # 来自Baidu_Text_transAPI.py
        }
        return default_configs
    
    def setupUi(self):
        self.setWindowTitle("设置")
        self.setFixedSize(580, 550)  # 增加高度以容纳翻译配置
        layout = QVBoxLayout()
        layout.setSpacing(10)  # 增加整体间距
        
        # 创建选项卡控件
        tab_widget = QTabWidget()
        tab_widget.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #c0c0c0;
                background-color: #ffffff;
            }
            QTabBar::tab {
                background-color: #f0f0f0;
                border: 1px solid #c0c0c0;
                padding: 8px 16px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                border-bottom-color: #ffffff;
            }
        """)
        
        # API设置选项卡
        api_tab = QWidget()
        api_main_layout = QVBoxLayout()
        api_main_layout.setSpacing(8)  # 减少分组间距，为百度翻译部分腾出空间
        api_main_layout.setContentsMargins(15, 10, 15, 10)  # 减少内边距
        
        # 语音转写API配置
        self.xunfei_appid = QLineEdit()
        self.xunfei_apikey = QLineEdit()
        self.xunfei_apisecret = QLineEdit()
        self.xunfei_apisecret.setEchoMode(QLineEdit.Password)
        
        # 语音合成专用TTS API配置
        self.xunfei_tts_appid = QLineEdit()
        self.xunfei_tts_apikey = QLineEdit()
        self.xunfei_tts_apisecret = QLineEdit()
        self.xunfei_tts_apisecret.setEchoMode(QLineEdit.Password)
        
        self.baidu_appid = QLineEdit()
        self.baidu_appkey = QLineEdit()
        self.baidu_appkey.setEchoMode(QLineEdit.Password)
        
        # 创建分组 - 使用更好的样式
        group_style = """
            QGroupBox {
                font-weight: bold;
                border: 2px solid #cccccc;
                border-radius: 6px;
                margin-top: 10px;
                padding-top: 8px;
                background-color: #fafafa;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 8px 0 8px;
                color: #333333;
                background-color: #ffffff;
                border-radius: 3px;
            }
        """
        
        stt_group = QGroupBox("🎤 科大讯飞语音转写API (STT)")
        stt_group.setStyleSheet(group_style)
        stt_layout = QFormLayout()
        stt_layout.setVerticalSpacing(6)  # 减少行间距
        stt_layout.setHorizontalSpacing(10)  
        stt_layout.setContentsMargins(15, 15, 15, 10)  # 减少内边距
        stt_layout.addRow("APPID:", self.xunfei_appid)
        stt_layout.addRow("APIKey:", self.xunfei_apikey)
        stt_layout.addRow("APISecret:", self.xunfei_apisecret)
        stt_group.setLayout(stt_layout)
        
        tts_group = QGroupBox("🗣️ 科大讯飞语音合成API (TTS)")
        tts_group.setStyleSheet(group_style)
        tts_layout = QFormLayout()
        tts_layout.setVerticalSpacing(6)  # 减少行间距
        tts_layout.setHorizontalSpacing(10)
        tts_layout.setContentsMargins(15, 15, 15, 10)  # 减少内边距
        tts_layout.addRow("APPID:", self.xunfei_tts_appid)
        tts_layout.addRow("APIKey:", self.xunfei_tts_apikey)
        tts_layout.addRow("APISecret:", self.xunfei_tts_apisecret)
        tts_group.setLayout(tts_layout)
        
        baidu_group = QGroupBox("🌐 百度翻译API")
        baidu_group.setStyleSheet(group_style)
        baidu_layout = QFormLayout()
        baidu_layout.setVerticalSpacing(6)  # 减少行间距
        baidu_layout.setHorizontalSpacing(10)
        baidu_layout.setContentsMargins(15, 15, 15, 15)  # 调整内边距为百度翻译API留出更多空间
        
        # API基础配置
        baidu_layout.addRow("APPID:", self.baidu_appid)
        baidu_layout.addRow("AppKey:", self.baidu_appkey)
        
        # 翻译类型选择
        self.translation_type = QComboBox()
        self.translation_type.addItems(["通用翻译", "领域翻译"])
        self.translation_type.setToolTip("选择使用通用翻译API还是垂直领域翻译API")
        self.translation_type.setMinimumWidth(180)  # 设置最小宽度
        self.translation_type.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.translation_type.currentTextChanged.connect(self.onTranslationTypeChanged)
        
        # 领域选择（默认隐藏）
        self.translation_domain = QComboBox()
        self.translation_domain.addItems([
            "it (信息技术)",
            "finance (金融)", 
            "machinery (机械)",
            "senimed (生物医学)",
            "novel (网络文学)",
            "academic (学术论文)",
            "aerospace (航空航天)",
            "wiki (人文社科)",
            "news (新闻资讯)",
            "law (法律法规)",
            "contract (合同)"
        ])
        self.translation_domain.setToolTip("选择专业领域以获得更准确的翻译结果")
        self.translation_domain.setMinimumWidth(180)  # 设置最小宽度
        self.translation_domain.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        
        # 直接在FormLayout中添加翻译配置，确保字体和对齐一致
        baidu_layout.addRow("翻译类型:", self.translation_type)
        
        # 翻译领域行（保存引用以便控制显示隐藏）
        self.translation_domain_label = QLabel("翻译领域:")
        baidu_layout.addRow(self.translation_domain_label, self.translation_domain)
        
        # 保存领域行的索引以便控制显示隐藏
        self.domain_row_index = baidu_layout.rowCount() - 1
        
        baidu_group.setLayout(baidu_layout)
        
        # 使用垂直布局并添加拉伸
        api_main_layout.addWidget(stt_group)
        api_main_layout.addWidget(tts_group)
        api_main_layout.addWidget(baidu_group)
        api_main_layout.addStretch()  # 添加底部拉伸
        
        api_tab.setLayout(api_main_layout)
        tab_widget.addTab(api_tab, "API 配置")
        
        # 语音设置选项卡
        voice_tab = QWidget()
        voice_main_layout = QVBoxLayout()
        voice_main_layout.setSpacing(20)  # 增加间距
        voice_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # 创建语音参数分组
        voice_params_group = QGroupBox("🎵 语音参数设置")
        voice_params_group.setStyleSheet(group_style)
        voice_params_layout = QFormLayout()
        voice_params_layout.setVerticalSpacing(12)
        voice_params_layout.setHorizontalSpacing(10)
        voice_params_layout.setContentsMargins(15, 20, 15, 15)
        
        # 语速设置 - 使用增强滑块
        self.voice_speed = EnhancedSlider(50, 200, 100, 5, "%")
        
        # 音量设置 - 使用增强滑块
        self.voice_volume = EnhancedSlider(0, 100, 80, 5, "%")
        
        voice_params_layout.addRow("语速 (50-200%):", self.voice_speed)
        voice_params_layout.addRow("音量 (0-100%):", self.voice_volume)
        voice_params_group.setLayout(voice_params_layout)
        
        # 创建发音人和质量设置分组
        voice_config_group = QGroupBox("🎤 发音人和质量设置")
        voice_config_group.setStyleSheet(group_style)
        voice_config_layout = QFormLayout()
        voice_config_layout.setVerticalSpacing(12)
        voice_config_layout.setHorizontalSpacing(10)
        voice_config_layout.setContentsMargins(15, 20, 15, 15)
        
        # 中文发音人选择
        self.voice_type_cn = QComboBox()
        self.voice_type_cn.addItems([
            "xiaoyan (女声·亲和)",
            "aisjiuxu (男声·专业)",
            "aisxping (男声·成熟)",
            "aisjinger (女声·温暖)",
            "aisbabyxu (童声·可爱)"
        ])
        
        # 英文发音人选择
        self.voice_type_en = QComboBox()
        self.voice_type_en.addItems([
            "x4_EnUs_Laura_education (女声·教育)",
            "x4_EnUs_Alex_education (男声·教育)",
            "x4_EnUs_Emma_formal (女声·正式)",
            "x4_EnUs_Chris_formal (男声·正式)"
        ])
        
        # 输出质量
        self.output_quality = QComboBox()
        self.output_quality.addItems(["标准质量", "高质量", "超清质量"])
        self.output_quality.setCurrentText("高质量")
        
        # 字幕嵌入方式
        self.subtitle_mode = QComboBox()
        self.subtitle_mode.addItems([
            "硬字幕（烧录到视频）",
            "软字幕（独立字幕轨道）",
            "同时生成硬字幕和软字幕"
        ])
        self.subtitle_mode.setCurrentText("硬字幕（烧录到视频）")
        self.subtitle_mode.setToolTip(
            "硬字幕：字幕永久嵌入视频画面，任何播放器都能看到\n"
            "软字幕：字幕作为独立轨道，可在播放器中控制开关\n"
            "同时生成：提供两种选择"
        )
        
        voice_config_layout.addRow("中文发音人:", self.voice_type_cn)
        voice_config_layout.addRow("英文发音人:", self.voice_type_en)
        voice_config_layout.addRow("输出质量:", self.output_quality)
        voice_config_layout.addRow("字幕嵌入方式:", self.subtitle_mode)
        voice_config_group.setLayout(voice_config_layout)
        
        # 添加到主布局
        voice_main_layout.addWidget(voice_params_group)
        voice_main_layout.addWidget(voice_config_group)
        voice_main_layout.addStretch()
        
        voice_tab.setLayout(voice_main_layout)
        tab_widget.addTab(voice_tab, "语音设置")
        
        # 应用设置选项卡
        app_tab = QWidget()
        app_main_layout = QVBoxLayout()
        app_main_layout.setSpacing(20)
        app_main_layout.setContentsMargins(15, 15, 15, 15)
        
        # 创建基础设置分组
        basic_settings_group = QGroupBox("⚙️ 基础设置")
        basic_settings_group.setStyleSheet(group_style)
        basic_settings_layout = QFormLayout()
        basic_settings_layout.setVerticalSpacing(12)
        basic_settings_layout.setHorizontalSpacing(10)
        basic_settings_layout.setContentsMargins(15, 20, 15, 15)
        
        self.auto_save = QCheckBox("自动保存配置")
        self.auto_save.setChecked(True)
        self.auto_save.setToolTip("程序关闭时自动保存当前配置")
        
        self.enable_cache = QCheckBox("启用音频缓存")
        self.enable_cache.setChecked(True)
        self.enable_cache.setToolTip("缓存合成的音频文件，避免重复合成相同内容")
        
        basic_settings_layout.addRow("自动保存:", self.auto_save)
        basic_settings_layout.addRow("音频缓存:", self.enable_cache)
        basic_settings_group.setLayout(basic_settings_layout)
        
        # 创建性能设置分组
        performance_group = QGroupBox("🚀 性能设置")
        performance_group.setStyleSheet(group_style)
        performance_layout = QFormLayout()
        performance_layout.setVerticalSpacing(12)
        performance_layout.setHorizontalSpacing(10)
        performance_layout.setContentsMargins(15, 20, 15, 15)
        
        self.concurrent_count = QComboBox()
        self.concurrent_count.addItems([
            "1个文件 (单线程，稳定)",
            "2个文件 (双线程，平衡)",
            "3个文件 (多线程，较快)",
            "4个文件 (最大并发，最快)"
        ])
        self.concurrent_count.setCurrentIndex(0)  # 默认单线程
        self.concurrent_count.setToolTip("同时处理的文件数量，数值越大处理越快但占用资源更多")
        
        self.log_level = QComboBox()
        self.log_level.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        self.log_level.setCurrentText("INFO")
        self.log_level.setToolTip("设置日志输出详细程度")
        
        performance_layout.addRow("并发处理数:", self.concurrent_count)
        performance_layout.addRow("日志级别:", self.log_level)
        performance_group.setLayout(performance_layout)
        
        # 添加到主布局
        app_main_layout.addWidget(basic_settings_group)
        app_main_layout.addWidget(performance_group)
        app_main_layout.addStretch()
        
        app_tab.setLayout(app_main_layout)
        tab_widget.addTab(app_tab, "应用设置")
        
        # 按钮区域
        button_container = QWidget()
        button_container.setStyleSheet("""
            QWidget {
                background-color: #f8f9fa;
                border-top: 1px solid #dee2e6;
            }
        """)
        button_layout = QHBoxLayout(button_container)
        button_layout.setContentsMargins(15, 10, 15, 10)
        button_layout.setSpacing(8)
        
        # 配置管理按钮组
        config_group = QWidget()
        config_layout = QHBoxLayout(config_group)
        config_layout.setContentsMargins(0, 0, 0, 0)
        config_layout.setSpacing(5)
        
        export_btn = QPushButton("📤 导出配置")
        import_btn = QPushButton("📥 导入配置")
        reset_btn = QPushButton("🔄 重置默认")
        
        # 设置按钮样式
        button_style = """
            QPushButton {
                padding: 6px 12px;
                border: 1px solid #ced4da;
                border-radius: 4px;
                background-color: #ffffff;
                color: #495057;
            }
            QPushButton:hover {
                background-color: #e9ecef;
                border-color: #adb5bd;
            }
            QPushButton:pressed {
                background-color: #dee2e6;
            }
        """
        
        for btn in [export_btn, import_btn, reset_btn]:
            btn.setStyleSheet(button_style)
            btn.setMinimumWidth(100)
        
        export_btn.clicked.connect(self.exportSettings)
        import_btn.clicked.connect(self.importSettings)
        reset_btn.clicked.connect(self.resetSettings)
        
        config_layout.addWidget(export_btn)
        config_layout.addWidget(import_btn)
        config_layout.addWidget(reset_btn)
        
        # 主要操作按钮组
        action_group = QWidget()
        action_layout = QHBoxLayout(action_group)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)
        
        save_btn = QPushButton("✅ 保存")
        cancel_btn = QPushButton("❌ 取消")
        
        # 主要按钮样式
        save_btn.setStyleSheet("""
            QPushButton {
                padding: 8px 20px;
                border: none;
                border-radius: 4px;
                background-color: #28a745;
                color: white;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:pressed {
                background-color: #1e7e34;
            }
        """)
        
        cancel_btn.setStyleSheet("""
            QPushButton {
                padding: 8px 20px;
                border: 1px solid #6c757d;
                border-radius: 4px;
                background-color: #ffffff;
                color: #6c757d;
            }
            QPushButton:hover {
                background-color: #6c757d;
                color: white;
            }
            QPushButton:pressed {
                background-color: #5a6268;
            }
        """)
        
        save_btn.clicked.connect(self.saveSettings)
        cancel_btn.clicked.connect(self.reject)
        
        action_layout.addWidget(save_btn)
        action_layout.addWidget(cancel_btn)
        
        # 组装按钮布局
        button_layout.addWidget(config_group)
        button_layout.addStretch()
        button_layout.addWidget(action_group)
        
        layout.addWidget(tab_widget)
        layout.addWidget(button_container)
        
        self.setLayout(layout)
        
        # 初始化翻译类型的可见性
        self.onTranslationTypeChanged()

    def loadSettings(self):
        """加载设置"""
        # 首先获取默认配置
        default_configs = self.extractDefaultConfigs()
        
        try:
            if os.path.exists('config.json'):
                with open('config.json', 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                    # 如果config.json存在，优先使用其中的配置，否则使用默认配置
                    # 语音转写API配置
                    self.xunfei_appid.setText(settings.get('xunfei_appid', default_configs['xunfei_appid']))
                    self.xunfei_apikey.setText(settings.get('xunfei_apikey', default_configs['xunfei_apikey']))
                    self.xunfei_apisecret.setText(settings.get('xunfei_apisecret', default_configs['xunfei_apisecret']))
                    
                    # 语音合成TTS API配置
                    self.xunfei_tts_appid.setText(settings.get('xunfei_tts_appid', default_configs.get('xunfei_tts_appid', default_configs['xunfei_appid'])))
                    self.xunfei_tts_apikey.setText(settings.get('xunfei_tts_apikey', default_configs.get('xunfei_tts_apikey', default_configs['xunfei_apikey'])))
                    self.xunfei_tts_apisecret.setText(settings.get('xunfei_tts_apisecret', default_configs.get('xunfei_tts_apisecret', default_configs['xunfei_apisecret'])))
                    
                    # 百度翻译API配置
                    self.baidu_appid.setText(settings.get('baidu_appid', default_configs['baidu_appid']))
                    self.baidu_appkey.setText(settings.get('baidu_appkey', default_configs['baidu_appkey']))
                    self.translation_type.setCurrentText(settings.get('translation_type', '通用翻译'))
                    self.translation_domain.setCurrentText(settings.get('translation_domain', 'it (信息技术)'))
                    # 根据翻译类型设置领域的可见性
                    self.onTranslationTypeChanged()
                    
                    # 加载语音设置
                    self.voice_speed.setValue(settings.get('voice_speed', 100))
                    self.voice_volume.setValue(settings.get('voice_volume', 80))
                    
                    # 加载中文发音人设置
                    voice_type_cn = settings.get('voice_type_cn', 'xiaoyan (女声·亲和)')
                    for i in range(self.voice_type_cn.count()):
                        if voice_type_cn.split(' ')[0] in self.voice_type_cn.itemText(i):
                            self.voice_type_cn.setCurrentIndex(i)
                            break
                    
                    # 加载英文发音人设置
                    voice_type_en = settings.get('voice_type_en', 'x4_EnUs_Laura_education (女声·教育)')
                    for i in range(self.voice_type_en.count()):
                        if voice_type_en.split(' ')[0] in self.voice_type_en.itemText(i):
                            self.voice_type_en.setCurrentIndex(i)
                            break
                    
                    # 加载其他设置
                    self.output_quality.setCurrentText(settings.get('output_quality', '高质量'))
                    self.subtitle_mode.setCurrentText(settings.get('subtitle_mode', '硬字幕（烧录到视频）'))
                    self.auto_save.setChecked(settings.get('auto_save', True))
                    self.enable_cache.setChecked(settings.get('enable_cache', True))
                    concurrent_count = settings.get('concurrent_count', 1)
                    self.concurrent_count.setCurrentIndex(concurrent_count - 1)  # 转换为索引
                    self.log_level.setCurrentText(settings.get('log_level', 'INFO'))
            else:
                # 如果config.json不存在，直接使用默认配置
                self.xunfei_appid.setText(default_configs['xunfei_appid'])
                self.xunfei_apikey.setText(default_configs['xunfei_apikey'])
                self.xunfei_apisecret.setText(default_configs['xunfei_apisecret'])
                # TTS API配置默认和STT相同
                self.xunfei_tts_appid.setText(default_configs.get('xunfei_tts_appid', default_configs['xunfei_appid']))
                self.xunfei_tts_apikey.setText(default_configs.get('xunfei_tts_apikey', default_configs['xunfei_apikey']))
                self.xunfei_tts_apisecret.setText(default_configs.get('xunfei_tts_apisecret', default_configs['xunfei_apisecret']))
                self.baidu_appid.setText(default_configs['baidu_appid'])
                self.baidu_appkey.setText(default_configs['baidu_appkey'])
        except (IOError, json.JSONDecodeError) as e:
            QMessageBox.warning(self, "加载错误", f"无法加载配置文件 'config.json':\n{e}")
            # 发生错误时也使用默认配置
            self.xunfei_appid.setText(default_configs['xunfei_appid'])
            self.xunfei_apikey.setText(default_configs['xunfei_apikey'])
            self.xunfei_apisecret.setText(default_configs['xunfei_apisecret'])
            # TTS API配置默认和STT相同
            self.xunfei_tts_appid.setText(default_configs.get('xunfei_tts_appid', default_configs['xunfei_appid']))
            self.xunfei_tts_apikey.setText(default_configs.get('xunfei_tts_apikey', default_configs['xunfei_apikey']))
            self.xunfei_tts_apisecret.setText(default_configs.get('xunfei_tts_apisecret', default_configs['xunfei_apisecret']))
            self.baidu_appid.setText(default_configs['baidu_appid'])
            self.baidu_appkey.setText(default_configs['baidu_appkey'])

    def saveSettings(self):
        """保存设置"""
        settings = {
            # 语音转写API配置
            'xunfei_appid': self.xunfei_appid.text(),
            'xunfei_apikey': self.xunfei_apikey.text(),
            'xunfei_apisecret': self.xunfei_apisecret.text(),
            # 语音合成TTS API配置
            'xunfei_tts_appid': self.xunfei_tts_appid.text(),
            'xunfei_tts_apikey': self.xunfei_tts_apikey.text(),
            'xunfei_tts_apisecret': self.xunfei_tts_apisecret.text(),
            # 百度翻译API配置
            'baidu_appid': self.baidu_appid.text(),
            'baidu_appkey': self.baidu_appkey.text(),
            'translation_type': self.translation_type.currentText(),
            'translation_domain': self.translation_domain.currentText(),
            # 语音设置
            'voice_speed': self.voice_speed.value(),
            'voice_volume': self.voice_volume.value(),
            'voice_type_cn': self.voice_type_cn.currentText(),  # 中文发音人
            'voice_type_en': self.voice_type_en.currentText(),  # 英文发音人
            'voice_type': self.voice_type_cn.currentText().split(' (')[0],  # 保留兼容性
            'output_quality': self.output_quality.currentText(),
            'subtitle_mode': self.subtitle_mode.currentText(),
            # 应用设置
            'auto_save': self.auto_save.isChecked(),
            'enable_cache': self.enable_cache.isChecked(),
            'concurrent_count': self.concurrent_count.currentIndex() + 1,  # 转换为数值
            'log_level': self.log_level.currentText(),
        }
        
        try:
            with open('config.json', 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=4)
            
            # 发送配置更新信号
            self.configUpdated.emit()
            
            QMessageBox.information(self, "提示", "设置保存成功！")
            self.accept()
        except IOError as e:
            QMessageBox.critical(self, "保存错误", f"无法保存配置文件 'config.json':\n{e}")
    
    def exportSettings(self):
        """导出配置"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出配置", "config_backup.json", "JSON 文件 (*.json)"
        )
        if file_path:
            try:
                settings = {
                    'xunfei_appid': self.xunfei_appid.text(),
                    'xunfei_apikey': self.xunfei_apikey.text(),
                    'xunfei_apisecret': self.xunfei_apisecret.text(),
                    'baidu_appid': self.baidu_appid.text(),
                    'baidu_appkey': self.baidu_appkey.text(),
                    'voice_speed': self.voice_speed.value(),
                    'voice_volume': self.voice_volume.value(),
                    # 删除voice_pitch - 实际处理中不使用
                    'voice_type_cn': self.voice_type_cn.currentText(),
                    'voice_type_en': self.voice_type_en.currentText(),
                    'voice_type': self.voice_type_cn.currentText().split(' (')[0],
                    'output_quality': self.output_quality.currentText(),
                    'subtitle_mode': self.subtitle_mode.currentText(),
                    'auto_save': self.auto_save.isChecked(),
                    'enable_cache': self.enable_cache.isChecked(),
                    'concurrent_count': self.concurrent_count.currentIndex() + 1,  # 转换为数值
                    'log_level': self.log_level.currentText(),
                }
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(settings, f, ensure_ascii=False, indent=4)
                QMessageBox.information(self, "提示", "配置导出成功！")
            except Exception as e:
                QMessageBox.critical(self, "导出错误", f"导出配置失败：{str(e)}")
    
    def importSettings(self):
        """导入配置"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "导入配置", "", "JSON 文件 (*.json)"
        )
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    settings = json.load(f)
                
                # 更新界面
                self.xunfei_appid.setText(settings.get('xunfei_appid', ''))
                self.xunfei_apikey.setText(settings.get('xunfei_apikey', ''))
                self.xunfei_apisecret.setText(settings.get('xunfei_apisecret', ''))
                self.baidu_appid.setText(settings.get('baidu_appid', ''))
                self.baidu_appkey.setText(settings.get('baidu_appkey', ''))
                
                self.voice_speed.setValue(settings.get('voice_speed', 100))
                self.voice_volume.setValue(settings.get('voice_volume', 80))
                # 删除voice_pitch读取 - 实际处理中不使用
                
                # 中文发音人设置
                voice_type_cn = settings.get('voice_type_cn', 'xiaoyan (女声·亲和)')
                for i in range(self.voice_type_cn.count()):
                    if voice_type_cn.split(' ')[0] in self.voice_type_cn.itemText(i):
                        self.voice_type_cn.setCurrentIndex(i)
                        break
                
                # 英文发音人设置
                voice_type_en = settings.get('voice_type_en', 'x4_EnUs_Laura_education (女声·教育)')
                for i in range(self.voice_type_en.count()):
                    if voice_type_en.split(' ')[0] in self.voice_type_en.itemText(i):
                        self.voice_type_en.setCurrentIndex(i)
                        break
                
                quality = settings.get('output_quality', '高质量')
                self.output_quality.setCurrentText(quality)
                self.subtitle_mode.setCurrentText(settings.get('subtitle_mode', '硬字幕（烧录到视频）'))
                
                self.auto_save.setChecked(settings.get('auto_save', True))
                self.enable_cache.setChecked(settings.get('enable_cache', True))
                concurrent_count = settings.get('concurrent_count', 1)
                self.concurrent_count.setCurrentIndex(concurrent_count - 1)  # 转换为索引
                self.log_level.setCurrentText(settings.get('log_level', 'INFO'))
                
                QMessageBox.information(self, "提示", "配置导入成功！")
            except Exception as e:
                QMessageBox.critical(self, "导入错误", f"导入配置失败：{str(e)}")
    
    def resetSettings(self):
        """重置为默认设置"""
        reply = QMessageBox.question(
            self, "确认重置", "确定要重置为默认设置吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            # 重置API配置为默认值
            defaults = self.extractDefaultConfigs()
            self.xunfei_appid.setText(defaults['xunfei_appid'])
            self.xunfei_apikey.setText(defaults['xunfei_apikey'])
            self.xunfei_apisecret.setText(defaults['xunfei_apisecret'])
            self.baidu_appid.setText(defaults['baidu_appid'])
            self.baidu_appkey.setText(defaults['baidu_appkey'])
            
            # 重置语音设置
            self.voice_speed.setValue(100)
            self.voice_volume.setValue(80)
            # 删除voice_pitch重置 - 实际处理中不使用
            self.voice_type_cn.setCurrentIndex(0)
            self.voice_type_en.setCurrentIndex(0)
            self.output_quality.setCurrentText("高质量")
            self.subtitle_mode.setCurrentText("硬字幕（烧录到视频）")
            
            # 重置应用设置
            self.auto_save.setChecked(True)
            self.enable_cache.setChecked(True)
            self.concurrent_count.setValue(1)
            self.log_level.setCurrentText("INFO")

    def onTranslationTypeChanged(self):
        """翻译类型切换时的回调"""
        is_domain_translation = self.translation_type.currentText() == "领域翻译"
        
        # 控制翻译领域标签和控件的可见性
        if hasattr(self, 'translation_domain_label') and hasattr(self, 'translation_domain'):
            self.translation_domain_label.setVisible(is_domain_translation)
            self.translation_domain.setVisible(is_domain_translation)

class ProcessThread(QThread):
    """处理线程"""
    progress = pyqtSignal(int, str) # NEW: 进度信号同时传递文本
    finished = pyqtSignal(bool, str)
    subtitle_ready = pyqtSignal(str, str)  # 新增：字幕准备信号(字幕内容, 类型)
    review_required = pyqtSignal()  # 新增：请求用户审核字幕信号
    paused = pyqtSignal()  # 新增：暂停信号
    resumed = pyqtSignal()  # 新增：恢复信号
    
    def __init__(self, video_path, save_path, conversion_type, voice_params=None):
        super().__init__()
        self.video_path = video_path
        self.save_path = save_path
        self.conversion_type = conversion_type
        self.voice_params = voice_params or {}
        # NEW: 线程安全停止和暂停标志位
        self._is_running = True
        self._is_paused = False
        self._should_stop = False
        self._waiting_for_review = False  # 等待用户审核字幕
        
        # 初始化路径管理器和文件操作助手 - 传递视频文件名以生成唯一前缀
        self.path_manager = SubtitlePathManager(save_path, video_path)
        self.file_helper = FileOperationHelper()
    
    def get_ffmpeg_path(self):
        """获取FFmpeg路径，优先使用内置版本"""
        # 检查当前目录下的ffmpeg文件夹
        current_dir = os.path.dirname(os.path.abspath(__file__))
        ffmpeg_local = os.path.join(current_dir, 'ffmpeg', 'bin', 'ffmpeg.exe')
        
        if os.path.exists(ffmpeg_local):
            print(f"✅ 使用内置FFmpeg: {ffmpeg_local}")
            return ffmpeg_local
        
        # 检查ffmpeg文件夹（相对路径）
        ffmpeg_relative = os.path.join(current_dir, 'ffmpeg.exe')
        if os.path.exists(ffmpeg_relative):
            print(f"✅ 使用相对路径FFmpeg: {ffmpeg_relative}")
            return ffmpeg_relative
        
        # 如果内置版本不存在，尝试系统PATH中的ffmpeg
        try:
            result = subprocess.run(['where', 'ffmpeg'], capture_output=True, text=True, shell=True)
            if result.returncode == 0:
                system_ffmpeg = result.stdout.strip().split('\n')[0]
                print(f"⚠️ 使用系统FFmpeg: {system_ffmpeg}")
                return system_ffmpeg
        except Exception:
            pass
        
        # 如果都找不到，返回默认名称（可能会失败，但会给出明确错误信息）
        print(f"❌ 未找到FFmpeg，将尝试使用默认名称")
        return 'ffmpeg'
    
    def detectLanguage(self, text):
        """检测文本语言（改进版）- 更准确的中英文识别"""
        if not text:
            return "unknown"
        
        # 清理文本，去除数字、标点符号、时间戳等
        import re
        clean_text = re.sub(r'\d+\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}\n', '', text)
        clean_text = re.sub(r'^\d+\n', '', clean_text, flags=re.MULTILINE)
        clean_text = re.sub(r'[^\w\s\u4e00-\u9fff]', ' ', clean_text)
        clean_text = ' '.join(clean_text.split())  # 规范化空格
        
        if not clean_text:
            return "unknown"
        

        
        # 检测中文字符（包括中文标点）
        chinese_chars = sum(1 for char in clean_text if '\u4e00' <= char <= '\u9fff')
        
        # 检测英文字符（只计算字母）
        english_chars = sum(1 for char in clean_text if char.isascii() and char.isalpha())
        
        # 检测常见英文单词（扩展词汇表）
        english_words = [
            'the', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 
            'this', 'that', 'is', 'are', 'was', 'were', 'will', 'have', 'has', 'had', 
            'do', 'does', 'did', 'can', 'could', 'should', 'would', 'may', 'might', 
            'must', 'shall', 'from', 'up', 'out', 'about', 'into', 'over', 'under',
            'you', 'your', 'we', 'our', 'they', 'their', 'he', 'she', 'it', 'his', 'her',
            'what', 'when', 'where', 'why', 'how', 'who', 'which', 'there', 'here',
            'now', 'then', 'today', 'tomorrow', 'yesterday', 'time', 'day', 'year',
            'good', 'bad', 'big', 'small', 'new', 'old', 'first', 'last', 'long', 'short',
            'right', 'left', 'high', 'low', 'hot', 'cold', 'fast', 'slow', 'easy', 'hard'
        ]
        
        # 检测英文单词出现次数
        text_lower = clean_text.lower()
        english_word_count = sum(1 for word in english_words if f' {word} ' in f' {text_lower} ')
        
        # 检测常见中文词汇
        chinese_words = [
            '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
            '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看',
            '好', '自己', '这', '那', '什么', '时候', '可以', '现在', '知道', '这个',
            '我们', '他们', '她们', '这样', '那样', '因为', '所以', '但是', '如果'
        ]
        
        chinese_word_count = sum(1 for word in chinese_words if word in clean_text)
        
        total_chars = chinese_chars + english_chars
        
        print(f"语言检测统计:")
        print(f"  中文字符: {chinese_chars}")
        print(f"  英文字符: {english_chars}")
        print(f"  英文常用词: {english_word_count}")
        print(f"  中文常用词: {chinese_word_count}")
        print(f"  总字符数: {total_chars}")
        
        if total_chars == 0:
            return "unknown"
        
        chinese_ratio = chinese_chars / total_chars if total_chars > 0 else 0
        english_ratio = english_chars / total_chars if total_chars > 0 else 0
        
        # 判断逻辑
        if chinese_chars > 0 and (chinese_word_count >= 2 or chinese_ratio > 0.2):
            return "chinese"
        
        if english_word_count >= 3 or (english_chars > chinese_chars and english_ratio > 0.5):
            return "english"
        
        if chinese_chars > 0 and english_chars > 0:
            return "chinese" if chinese_chars > english_chars else "english"
        
        if chinese_chars > english_chars:
            return "chinese"
        elif english_chars > chinese_chars:
            return "english"
        
        return "chinese"

    def continue_after_review(self, edited_content=None):
        """用户确认字幕后继续执行"""
        if edited_content:
            self.voice_params['edited_subtitle_content'] = edited_content
        self._waiting_for_review = False
        print("▶️ 用户确认字幕，继续处理...")

    def run(self):
        try:
            # 确保输出目录存在
            if not self.path_manager.ensure_directory_exists():
                raise Exception(f"无法创建输出目录: {self.save_path}")
            
            # --- 步骤 1: 提取音频 ---
            if not self._check_pause_state(): return
            self.progress.emit(5, "正在提取音频...")
            
            # 使用路径管理器获取音频文件路径 - 传递自定义文件名
            expected_audio_path = self.path_manager.get_audio_path()
            self.progress.emit(8, "正在解码视频...")
            wav_path = generateWav.run(
                self.video_path, 
                self.save_path,
                self.path_manager.get_extracted_audio_filename()
            )
            self.progress.emit(12, "音频提取完成...")
            
            # 验证音频文件是否成功生成
            audio_info = self.path_manager.get_file_info(wav_path)
            if not audio_info['exists']:
                raise FileNotFoundError(f"音频提取失败，文件不存在: {wav_path}")
            
            print(f"音频文件已生成: {wav_path} ({audio_info['size_mb']:.2f}MB)")
            
            # --- 步骤 2: 生成无声视频 ---
            if not self._check_pause_state(): return
            self.progress.emit(15, "正在生成无声视频...")
            
            expected_video_path = self.path_manager.get_video_without_audio_path()
            self.progress.emit(18, "处理视频轨道...")
            video_without_sound = addNewSound.del_audio(
                self.video_path, 
                self.save_path,
                self.path_manager.get_silent_video_filename()
            )
            self.progress.emit(22, "无声视频生成完成...")
            
            # 验证无声视频文件
            video_info = self.path_manager.get_file_info(video_without_sound)
            if not video_info['exists']:
                raise FileNotFoundError(f"无声视频生成失败: {video_without_sound}")
            
            print(f"无声视频已生成: {video_without_sound} ({video_info['size_mb']:.2f}MB)")
            
            # --- 步骤 3: 语音识别 ---
            if not self._check_pause_state(): return
            
            # 检查是否有外部上传的字幕
            external_subtitle = self.voice_params.get('external_subtitle_path')
            if external_subtitle and os.path.exists(external_subtitle):
                self.progress.emit(25, "检测到外部字幕...")
                self.progress.emit(28, "正在加载外部字幕...")
                
                # 复制外部字幕到目标位置
                target_subtitle_path = self.path_manager.get_original_subtitle_filename()
                import shutil
                try:
                    shutil.copy2(external_subtitle, os.path.join(self.save_path, target_subtitle_path))
                    self.progress.emit(35, "外部字幕加载完成...")
                    print(f"已使用外部字幕: {external_subtitle}")
                except Exception as e:
                    print(f"复制外部字幕失败: {e}")
                    # 如果复制失败，回退到语音识别
                    self.progress.emit(25, "加载失败，开始语音识别...")
                    self.progress.emit(28, "连接语音识别服务...")
                    video_to_txt.run(
                        wav_path, 
                        self.save_path,
                        self.path_manager.get_original_subtitle_filename()
                    )
                    self.progress.emit(35, "语音识别完成...")
            else:
                # 正常进行语音识别
                self.progress.emit(25, "正在识别语音...")
                self.progress.emit(28, "连接语音识别服务...")
                video_to_txt.run(
                    wav_path, 
                    self.save_path,
                    self.path_manager.get_original_subtitle_filename()
                )
                self.progress.emit(35, "语音识别完成...")
            
            # 读取原始字幕
            subtitle_file = self.path_manager.get_original_subtitle_path()
            original_text, _ = self.file_helper.read_subtitle_file(subtitle_file)
            self.subtitle_ready.emit(original_text, "original")
            
            # ========== 字幕审核暂停点 ==========
            # 发送审核请求信号，等待用户编辑后再继续
            self.progress.emit(40, "⏸️ 请检查字幕，编辑无误后点击\"继续\"...")
            self._waiting_for_review = True
            self.review_required.emit()
            
            # 阻塞等待用户确认 (主线程会调用 continue_after_review() 来解除等待)
            while self._waiting_for_review and self._is_running and not self._should_stop:
                import time
                time.sleep(0.1)  # 100ms 轮询
            
            if not self._is_running or self._should_stop:
                return  # 用户取消
            
            # 重新读取可能被编辑过的字幕文件
            edited_content = self.voice_params.get('edited_subtitle_content')
            if edited_content:
                # 用户在UI上编辑了字幕，保存到文件
                self.file_helper.write_subtitle_file(subtitle_file, edited_content)
                original_text = edited_content
                print("✅ 已使用用户编辑的字幕内容")
            
            self.progress.emit(45, "字幕确认完成，继续处理...")
            
            # 智能转换逻辑
            actual_conversion_type = self.conversion_type
            if self.conversion_type == "智能转换":
                if not self._is_running: return
                self.progress.emit(47, "正在分析语言...")
                detected_lang = self.detectLanguage(original_text)
                self.progress.emit(48, "语言分析完成...")
                
                if detected_lang == "chinese":
                    actual_conversion_type = "中文转英文"
                elif detected_lang == "english":
                    actual_conversion_type = "英文转中文"
                else:
                    actual_conversion_type = "英文转中文"
                
                # 根据实际转换类型选择正确的发音人
                if self.voice_params.get('voice_type') == "auto_detect":
                    if actual_conversion_type in ["中文转英文", "英文转英文"]:
                        # 目标语言是英文，使用英文发音人
                        voice_type = self.voice_params.get('voice_type_en', 'x4_EnUs_Laura_education')
                    else:
                        # 目标语言是中文，使用中文发音人
                        voice_type = self.voice_params.get('voice_type_cn', 'xiaoyan')
                    
                    # 更新voice_params中的voice_type
                    self.voice_params['voice_type'] = voice_type
                    print(f"🧠 智能转换：检测到 {detected_lang} -> {actual_conversion_type}，选择发音人：{voice_type}")
            
            # --- 步骤 4: 合成新语音 ---
            if not self._is_running: return
            self.progress.emit(50, f"正在进行{actual_conversion_type}...")
            
            # 生成输出路径
            base_name = os.path.basename(self.video_path)
            type_map = {
                "智能转换": "smart",
                "中文转英文": "cn_to_en", 
                "中文转中文": "cn_to_cn", 
                "英文转中文": "en_to_cn", 
                "英文转英文": "en_to_en"
            }
            conversion_suffix = type_map.get(actual_conversion_type, 'new')
            final_video_path = self.path_manager.get_output_video_path(base_name, conversion_suffix)

            # 语音参数
            voice_type = self.voice_params.get('voice_type', 'xiaoyan')
            speed = self.voice_params.get('speed', 100)
            volume = self.voice_params.get('volume', 80)
            quality = self.voice_params.get('quality', '高质量')

            # 语音合成 - 传递已提取的音频文件路径，避免重复提取
            converted_subtitle_file = None
            synthesis = unified_speech_synthesis.UnifiedSpeechSynthesis()
            
            # 设置缓存状态（从主窗口获取）
            try:
                enable_cache = self.parent().get_cache_enabled()
                synthesis.set_cache_enabled(enable_cache)
                print(f"🗂️ 音频缓存设置: {'启用' if enable_cache else '禁用'}")
            except Exception as e:
                print(f"⚠️ 获取缓存设置失败: {e}")
                synthesis.set_cache_enabled(True)  # 默认启用
            
            # ===== 优化：进度映射函数 =====
            # 语音合成内部使用 0-100%，需要映射到整体进度的 55%-92%
            def progress_callback(internal_progress, message):
                if self._is_running:
                    # 将内部 0-100% 映射到 55%-92%
                    # 内部0% -> 55%, 内部100% -> 92%
                    mapped_progress = 55 + int(internal_progress * 0.37)
                    self.progress.emit(mapped_progress, message)
            
            generated_video_path = synthesis.process_video(
                video_without_sound, subtitle_file, final_video_path,
                conversion_type=actual_conversion_type, voice_type=voice_type, 
                speed=speed, volume=volume, progress_callback=progress_callback,
                existing_audio_path=wav_path, quality=quality  # 传递质量参数
            )
            
            # 创建转换后字幕
            if actual_conversion_type in ["中文转英文", "英文转中文"]:
                converted_subtitle_file = self.createTranslatedSubtitle(
                    subtitle_file, 
                    "en" if "转英文" in actual_conversion_type else "zh", 
                    conversion_suffix
                )
            else:
                converted_subtitle_file = subtitle_file
            
            # 确定最终视频路径
            if generated_video_path and os.path.exists(generated_video_path):
                final_video_path = generated_video_path
            
            # 步骤5: 处理字幕
            if not self._is_running: return
            self.progress.emit(93, "处理字幕...")
            
            # 检查是否有编辑后的字幕内容
            edited_subtitle = self.voice_params.get('edited_subtitle_content')
            if edited_subtitle:
                # 使用编辑后的字幕内容重新写入文件
                success = self.file_helper.write_subtitle_file(subtitle_file, edited_subtitle, 'utf-8')
                if success:
                    print(f"✅ 已应用编辑后的字幕内容")
                    # 重新读取以确保一致性
                    original_text, _ = self.file_helper.read_subtitle_file(subtitle_file)
                else:
                    print(f"⚠️ 应用编辑字幕失败，使用原始内容")
            
            # 读取并发送转换后字幕
            if converted_subtitle_file and os.path.exists(converted_subtitle_file):
                converted_text, _ = self.file_helper.read_subtitle_file(converted_subtitle_file)
                self.subtitle_ready.emit(converted_text, "converted")
            else:
                self.subtitle_ready.emit(original_text, "converted")
                converted_subtitle_file = subtitle_file
            
            # 步骤6: 嵌入字幕
            if not self._is_running: return
            self.progress.emit(95, "嵌入字幕到视频...")
            
            if converted_subtitle_file and os.path.exists(converted_subtitle_file):
                # 从语音参数中获取字幕模式和双语选项
                subtitle_mode = self.voice_params.get('subtitle_mode', '硬字幕（烧录到视频）')
                generate_bilingual = self.voice_params.get('generate_bilingual', True)
                self.embedSubtitles(final_video_path, subtitle_file, converted_subtitle_file, actual_conversion_type, subtitle_mode, generate_bilingual)
            
            self.progress.emit(100, "处理完成！")
            self.finished.emit(True, final_video_path)
            
        except Exception as e:
            self.finished.emit(False, f"处理失败：{str(e)}")
    
    def createTranslatedSubtitle(self, original_subtitle_file, target_lang, conversion_suffix):
        """创建翻译后的字幕文件 - 使用增强的路径管理和错误处理"""
        try:
            # 使用文件操作助手安全读取原始字幕
            original_content, encoding = self.file_helper.read_subtitle_file(original_subtitle_file)
            lines = original_content.splitlines(keepends=True)
            
            # 使用路径管理器创建翻译后的字幕文件路径
            translated_subtitle_file = self.path_manager.get_translated_subtitle_path(conversion_suffix)
            
            print(f"开始创建翻译字幕: {original_subtitle_file} -> {translated_subtitle_file}")
            print(f"目标语言: {target_lang}, 转换后缀: {conversion_suffix}")
            
            # 解析和翻译字幕内容
            translated_lines = []
            i = 0
            translation_count = 0
            
            while i < len(lines):
                # 字幕序号
                if i < len(lines) and lines[i].strip().isdigit():
                    translated_lines.append(lines[i])  # 序号行
                    i += 1
                    
                    # 时间戳行
                    if i < len(lines) and '-->' in lines[i]:
                        translated_lines.append(lines[i])  # 时间戳行
                        i += 1
                        
                        # 字幕文本行（可能有多行）
                        text_lines = []
                        while i < len(lines) and lines[i].strip() and '-->' not in lines[i] and not lines[i].strip().isdigit():
                            text_lines.append(lines[i].strip())
                            i += 1
                        
                        if text_lines:
                            original_text = ' '.join(text_lines)
                            
                            # 翻译文本
                            try:
                                if target_lang == "zh":
                                    translated_text = self.translateToZh(original_text)
                                elif target_lang == "en":
                                    translated_text = self.translateToEn(original_text)
                                else:
                                    translated_text = original_text
                                
                                translated_lines.append(translated_text + '\n')
                                translation_count += 1
                                
                                if translation_count % 10 == 0:
                                    print(f"已翻译 {translation_count} 条字幕...")
                                    
                            except Exception as e:
                                print(f"翻译失败，使用原文: {e}")
                                translated_lines.append(original_text + '\n')
                        
                        # 空行
                        if i < len(lines) and not lines[i].strip():
                            translated_lines.append(lines[i])
                            i += 1
                    else:
                        i += 1
                else:
                    # 跳过无效行
                    if i < len(lines):
                        translated_lines.append(lines[i])
                    i += 1
            
            # 使用文件操作助手安全写入翻译后的字幕文件
            translated_content = ''.join(translated_lines)
            success = self.file_helper.write_subtitle_file(translated_subtitle_file, translated_content, 'utf-8')
            
            if success:
                # 验证生成的文件
                file_info = self.path_manager.get_file_info(translated_subtitle_file)
                if file_info['exists']:
                    print(f"✅ 翻译字幕文件已生成: {translated_subtitle_file}")
                    print(f"   文件大小: {file_info['size_mb']:.2f}MB, 翻译条数: {translation_count}")
                    return translated_subtitle_file
                else:
                    raise Exception("翻译字幕文件生成后验证失败")
            else:
                raise Exception("翻译字幕文件写入失败")
            
        except Exception as e:
            print(f"❌ 生成翻译字幕失败: {e}")
            print(f"   返回原始字幕文件: {original_subtitle_file}")
            return original_subtitle_file
    
    def translateToZh(self, text):
        """翻译为中文"""
        try:
            # 获取当前的翻译配置
            config = self.voice_params if hasattr(self, 'voice_params') and self.voice_params else {}
            translation_type = config.get('translation_type', '通用翻译')
            translation_domain = config.get('translation_domain', 'it (信息技术)')
            
            if translation_type == "领域翻译":
                # 提取领域代码（如 "it (信息技术)" -> "it"）
                domain = translation_domain.split(' ')[0]
                result = self.domainTranslate(text, 'en', 'zh', domain)
            else:
                # 通用翻译
                import Baidu_Text_transAPI
                result = Baidu_Text_transAPI.translate(text, 'en', 'zh')
            
            return result if result else text
        except Exception as e:
            print(f"翻译失败: {e}")
            return text
    
    def translateToEn(self, text):
        """翻译为英文"""
        try:
            # 获取当前的翻译配置
            config = self.voice_params if hasattr(self, 'voice_params') and self.voice_params else {}
            translation_type = config.get('translation_type', '通用翻译')
            translation_domain = config.get('translation_domain', 'it (信息技术)')
            
            if translation_type == "领域翻译":
                # 提取领域代码（如 "it (信息技术)" -> "it"）
                domain = translation_domain.split(' ')[0]
                result = self.domainTranslate(text, 'zh', 'en', domain)
            else:
                # 通用翻译
                import Baidu_Text_transAPI
                result = Baidu_Text_transAPI.translate(text, 'zh', 'en')
            
            return result if result else text
        except Exception as e:
            print(f"翻译失败: {e}")
            return text
    
    def domainTranslate(self, text, from_lang, to_lang, domain):
        """百度领域翻译API"""
        try:
            import http.client
            import hashlib
            import urllib
            import random
            import json
            
            # 获取配置
            config = self.voice_params if hasattr(self, 'voice_params') and self.voice_params else {}
            appid = config.get('baidu_appid', '')
            secret_key = config.get('baidu_appkey', '')
            
            if not appid or not secret_key:
                print("百度翻译API配置不完整，使用通用翻译")
                import Baidu_Text_transAPI
                return Baidu_Text_transAPI.translate(text, from_lang, to_lang)
            
            # 构建领域翻译请求参数
            salt = random.randint(32768, 65536)
            sign = appid + text + str(salt) + domain + secret_key
            sign = hashlib.md5(sign.encode()).hexdigest()
            
            myurl = '/api/trans/vip/fieldtranslate'
            myurl = myurl + '?appid=' + appid + '&q=' + urllib.parse.quote(text) + \
                    '&from=' + from_lang + '&to=' + to_lang + '&salt=' + str(salt) + \
                    '&domain=' + domain + '&sign=' + sign
            
            # 发送请求
            httpClient = http.client.HTTPConnection('api.fanyi.baidu.com')
            httpClient.request('GET', myurl)
            response = httpClient.getresponse()
            result_all = response.read().decode("utf-8")
            result = json.loads(result_all)
            httpClient.close()
            
            # 解析结果
            if 'trans_result' in result:
                return result['trans_result'][0]['dst']
            else:
                print(f"领域翻译失败: {result}")
                return text
                
        except Exception as e:
            print(f"领域翻译异常: {e}")
            # 失败时回退到通用翻译
            try:
                import Baidu_Text_transAPI
                return Baidu_Text_transAPI.translate(text, from_lang, to_lang)
            except:
                return text

    def embedSubtitles(self, video_file, original_subtitle_file, converted_subtitle_file=None, conversion_type="英文转英文", subtitle_mode="硬字幕（烧录到视频）", generate_bilingual=True):
        """
        [优化版] 使用优化后的addSrt模块进行字幕嵌入
        - 硬字幕：字幕烧录到视频画面（使用drawtext等方法）
        - 软字幕：字幕作为独立轨道（可在播放器中控制开关）
        - 双语字幕：支持标准语言代码和双语轨道
        - generate_bilingual: 是否生成双语字幕
        """
        import addSrt
        import os
        
        print(f"🎬 字幕嵌入模式: {subtitle_mode}")
        
        # 确定输出文件路径
        video_dir = os.path.dirname(video_file)
        video_name = os.path.splitext(os.path.basename(video_file))[0]
        
        # 检查是否需要双语字幕（由voice_params中的generate_bilingual标志决定）
        generate_bilingual = self.voice_params.get('generate_bilingual', True)
        need_bilingual = conversion_type in ["中文转英文", "英文转中文"] and generate_bilingual
        
        if need_bilingual and converted_subtitle_file and os.path.exists(converted_subtitle_file):
            # 双语字幕处理
            print(f"🌐 准备双语字幕嵌入...")
            
            # 使用与主处理流程相同的文件名，确保路径统一
            output_file = video_file  # 直接覆盖输入的视频文件
            
            # 备份双语字幕版本（保留带后缀的文件）
            conversion_suffix = conversion_type.replace("转", "_to_").replace("中文", "cn").replace("英文", "en")
            bilingual_backup = os.path.join(video_dir, f"{video_name}_{conversion_suffix}_bilingual.mp4")
            
            # 使用addSrt的增强版双语字幕功能
            result = addSrt.run_with_bilingual_subtitle_enhanced(
                video_file,
                original_subtitle_file,
                converted_subtitle_file,
                output_file,
                conversion_type,
                subtitle_mode,
                style_options=self.voice_params.get('subtitle_style') if hasattr(self, 'voice_params') and self.voice_params else None
            )
            
            if result['success'] and os.path.exists(output_file):
                print(f"✅ 双语字幕嵌入成功: {output_file}")
                
                # 处理备份文件
                try:
                    # 如果创建了双语字幕文件，显示信息
                    if result['bilingual_subtitle_file']:
                        print(f"📋 双语字幕文件已保存: {result['bilingual_subtitle_file']}")
                        
                    # 复制一份带后缀的视频版本作为备份 (注释掉以满足减少文件清理的要求)
                    if False: 
                        import shutil
                        shutil.copy2(output_file, bilingual_backup)
                        print(f"📋 双语字幕视频备份已保存: {bilingual_backup}")

                except Exception as e:
                    print(f"⚠️ 双语字幕后续处理失败: {e}")
                return True
            else:
                error_msg = result.get('error', '未知错误')
                print(f"❌ 双语字幕嵌入失败: {error_msg}，尝试单语字幕")
                # 回退到单语字幕
                need_bilingual = False
        
        if not need_bilingual:
            # 单语字幕处理
            print(f"📋 准备单语字幕嵌入...")
            
            # 选择要使用的字幕文件（优先使用转换后的字幕）
            subtitle_file = converted_subtitle_file if converted_subtitle_file and os.path.exists(converted_subtitle_file) else original_subtitle_file
            
            if not os.path.exists(subtitle_file):
                print(f"❌ 字幕文件不存在: {subtitle_file}")
                return False
            
            # 生成输出文件名
            mode_suffix = "_hard_subtitles" if subtitle_mode == "硬字幕（烧录到视频）" else "_soft_subtitles"
            output_file = os.path.join(video_dir, f"{video_name}{mode_suffix}.mp4")
            
            # 确定是否使用硬字幕
            is_hard_subtitle = subtitle_mode == "硬字幕（烧录到视频）"
            
            # 使用addSrt的单语字幕功能
            success = addSrt.run(
                video_file,
                subtitle_file,
                output_file,
                hard_subtitle=is_hard_subtitle,
                style_options=self.voice_params.get('subtitle_style') if hasattr(self, 'voice_params') and self.voice_params else None
            )
            
            if success and os.path.exists(output_file):
                mode_text = "硬字幕" if is_hard_subtitle else "软字幕"
                print(f"✅ {mode_text}嵌入成功: {output_file}")
                return True
            else:
                mode_text = "硬字幕" if is_hard_subtitle else "软字幕"
                print(f"❌ {mode_text}嵌入失败")
                return False
        
        return False

    def pause(self):
        """暂停处理"""
        self._is_paused = True
        self.paused.emit()
    
    def resume(self):
        """恢复处理"""
        self._is_paused = False
        self.resumed.emit()

    def stop(self):
        """完全停止线程"""
        self._should_stop = True
        self._is_running = False
        self._is_paused = False
    
    def _check_pause_state(self):
        """检查暂停状态，如果暂停则等待"""
        while self._is_paused and not self._should_stop:
            time.sleep(0.1)
        return not self._should_stop

class EnhancedMainWindow(QMainWindow):
    """增强版主窗口 v1.0"""
    def __init__(self):
        super().__init__()
        
        # 初始化状态
        self.output_path = ""
        self.video_path = ""
        self.process_thread = None
        self.is_paused = False
        self.last_subtitle_content = ""

        # 语音试听相关
        self.voice_preview_worker = None
        if QT_MULTIMEDIA_AVAILABLE:
            self.voice_preview_effect = QSoundEffect()
            self.voice_preview_effect.setVolume(0.9)
        else:
            self.voice_preview_effect = None

        # 设置应用图标
        app_icon.set_app_icon(self)
        
        # 初始化缩放管理器
        self.zoom_manager = ZoomManager(self)
        self.zoom_manager.zoomChanged.connect(self.applyZoom)
        
        # 初始化UI
        self.setupUi()
        self.loadConfigToUI()
        
        # 连接设置对话框的配置更新信号
        self.settings_dialog = None
        
        # 加载主题和快捷键
        self.loadSavedTheme()
        self.setupZoomShortcuts()
        
    def get_cache_enabled(self):
        """获取缓存启用状态"""
        try:
            if self.settings_dialog:
                return self.settings_dialog.enable_cache.isChecked()
            else:
                # 从保存的设置中读取
                import json
                try:
                    with open('settings.json', 'r', encoding='utf-8') as f:
                        settings = json.load(f)
                    return settings.get('enable_cache', True)
                except:
                    return True  # 默认启用
        except Exception as e:
            print(f"⚠️ 获取缓存设置失败: {e}")
            return True
    
    def loadConfigToUI(self):
        """从config.json加载配置并应用到主界面"""
        try:
            if os.path.exists('config.json'):
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    
                    # 应用语音设置到UI
                    if hasattr(self, 'speed_slider'):
                        speed_value = config.get('voice_speed', 100)
                        self.speed_slider.setValue(speed_value)
                        if hasattr(self, 'speed_value_edit'):
                            self.speed_value_edit.setText(str(speed_value))
                    
                    if hasattr(self, 'volume_slider'):
                        volume_value = config.get('voice_volume', 80)
                        self.volume_slider.setValue(volume_value)
                        if hasattr(self, 'volume_value_edit'):
                            self.volume_value_edit.setText(str(volume_value))
                    
                    # 应用中文发音人设置
                    if hasattr(self, 'voice_combo_cn'):
                        voice_type_cn = config.get('voice_type_cn', 'xiaoyan (女声·亲和)')
                        for i in range(self.voice_combo_cn.count()):
                            if voice_type_cn.split(' ')[0] in self.voice_combo_cn.itemText(i):
                                self.voice_combo_cn.setCurrentIndex(i)
                                break
                    
                    # 应用英文发音人设置
                    if hasattr(self, 'voice_combo_en'):
                        voice_type_en = config.get('voice_type_en', 'x4_EnUs_Laura_education (女声·教育)')
                        for i in range(self.voice_combo_en.count()):
                            if voice_type_en.split(' ')[0] in self.voice_combo_en.itemText(i):
                                self.voice_combo_en.setCurrentIndex(i)
                                break
                    
                    # 应用其他设置
                    if hasattr(self, 'quality_combo'):
                        self.quality_combo.setCurrentText(config.get('output_quality', '高质量'))
                    
                    # 更新发音人显示
                    if hasattr(self, 'conversion_combo'):
                        self.updateVoiceSelection()
                    
                    print(f"✅ 主界面配置已更新: 语速={config.get('voice_speed', 100)}, 音量={config.get('voice_volume', 80)}")
                    
        except Exception as e:
            print(f"加载配置到主界面失败: {e}")
    
    def onConfigUpdated(self):
        """配置更新时的回调"""
        print("收到配置更新信号，重新加载配置...")
        self.loadConfigToUI()
        
        # 如果有打开的批量处理对话框，也通知它更新配置
        if hasattr(self, '_batch_dialog_callback'):
            try:
                self._batch_dialog_callback()
            except Exception as e:
                print(f"通知批量处理对话框更新配置失败: {e}")
        
        QMessageBox.information(self, "配置更新", "设置已更新并应用到主界面和批量处理界面")
        
    def setupUi(self):
        self.setWindowTitle("智能双语视频语音转换系统")
        # 使用自定义应用程序图标
        try:
            custom_icon = app_icon.create_app_icon()
            self.setWindowIcon(custom_icon)
        except:
            # 备用方案：使用系统图标
            self.setWindowIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        
        # 优化窗口大小，确保布局合理
        self.setMinimumSize(900, 650)  # 减小最小高度适应紧凑布局
        self.resize(1100, 700)  # 减小初始高度适应紧凑布局
        
        # 窗口居中显示
        self.centerWindow()
        
        # 中央组件与主布局 - 改为垂直布局，标题在顶部居中
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # 优化边距和间距
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        # 标题区域 - 居中显示
        title_section = self.createTitleSection()
        main_layout.addLayout(title_section)
        
        # 内容区域 - 使用QSplitter实现可调节的左右分割
        self.content_splitter = QSplitter(Qt.Horizontal)
        self.content_splitter.setHandleWidth(6)
        self.content_splitter.setChildrenCollapsible(False)  # 防止面板完全折叠
        
        # 设置分割器样式
        self.content_splitter.setStyleSheet("""
            QSplitter::handle {
                background-color: #e0e0e0;
                border: 1px solid #c0c0c0;
                border-radius: 2px;
                margin: 2px;
            }
            QSplitter::handle:hover {
                background-color: #d0d0d0;
            }
            QSplitter::handle:pressed {
                background-color: #c0c0c0;
            }
        """)
        
        # 左侧控制区域（外层QScrollArea以适配小屏/半屏）
        left_container = QWidget()
        left_container.setMinimumWidth(450)
        left_layout = QVBoxLayout(left_container)
        left_layout.setSpacing(6)  # 减小间距
        left_layout.setContentsMargins(6, 6, 6, 6)  # 减小边距
        
        # 添加左侧各个功能区域
        left_layout.addWidget(self.createFileSection())
        left_layout.addWidget(self.createConversionSection())
        left_layout.addWidget(self.createProgressAndButtonSection())  # 合并进度和按钮
        left_layout.addWidget(self.createResultSection())
        left_layout.addStretch()  # 添加弹性空间
        
        # 右侧字幕显示区域（外层QScrollArea）
        right_container = QWidget()
        right_container.setMinimumWidth(300)
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(8, 8, 8, 8)
        right_layout.addWidget(self.createSubtitleSection())
        
        # 使用QScrollArea包裹左右区域，保证在小屏下可滚动
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.NoFrame)
        left_scroll.setWidget(left_container)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.NoFrame)
        right_scroll.setWidget(right_container)

        # 将左右区域添加到分割器
        self.content_splitter.addWidget(left_scroll)
        self.content_splitter.addWidget(right_scroll)
        
        # 设置初始分割比例：左侧60%，右侧40%
        self.content_splitter.setSizes([600, 400])
        self.content_splitter.setStretchFactor(0, 1)
        self.content_splitter.setStretchFactor(1, 1)
        
        # 添加分割器到主布局
        main_layout.addWidget(self.content_splitter, 1)  # 内容区域占主要空间
        
        try:
            app_icon.set_app_icon(self)
        except Exception as e:
            print(f"重置应用图标失败: {e}")

        self.createMenuBar()
        self.createStatusBar()
    
    def centerWindow(self):
        """将窗口居中显示在屏幕上，支持动态居中"""
        try:
            # 获取屏幕几何信息
            screen = QApplication.desktop().screenGeometry()
            # 获取窗口几何信息
            window = self.frameGeometry()
            
            # 计算居中位置
            center_x = (screen.width() - window.width()) // 2
            center_y = (screen.height() - window.height()) // 2
            
            # 确保窗口不会超出屏幕边界
            center_x = max(0, center_x)
            center_y = max(0, center_y)
            
            # 移动窗口到居中位置
            self.move(center_x, center_y)
            
        except Exception as e:
            print(f"居中窗口失败: {e}")
            # 备用方案：使用Qt的居中方法
            try:
                screen_geometry = QApplication.desktop().screenGeometry()
                window_geometry = self.frameGeometry()
                center_point = screen_geometry.center()
                window_geometry.moveCenter(center_point)
                self.move(window_geometry.topLeft())
            except Exception as e2:
                print(f"备用居中方法也失败: {e2}")
    
    def ensureWindowVisible(self):
        """确保窗口在屏幕可见范围内"""
        try:
            screen = QApplication.desktop().screenGeometry()
            window = self.frameGeometry()
            
            # 调整X坐标
            if window.right() > screen.right():
                self.move(screen.right() - window.width(), window.y())
            elif window.left() < screen.left():
                self.move(screen.left(), window.y())
            
            # 调整Y坐标
            if window.bottom() > screen.bottom():
                self.move(window.x(), screen.bottom() - window.height())
            elif window.top() < screen.top():
                self.move(window.x(), screen.top())
                
        except Exception as e:
            print(f"调整窗口位置失败: {e}")
    
    def setupZoomShortcuts(self):
        """设置缩放快捷键"""
        # Ctrl+Plus 放大 - 使用不同的快捷键避免冲突
        zoom_in_shortcut = QShortcut(QKeySequence("Ctrl+Shift+="), self)
        zoom_in_shortcut.activated.connect(self.zoom_manager.zoomIn)
        
        # Ctrl+Minus 缩小 - 使用不同的快捷键避免冲突
        zoom_out_shortcut = QShortcut(QKeySequence("Ctrl+Shift+-"), self)
        zoom_out_shortcut.activated.connect(self.zoom_manager.zoomOut)
        
        # Ctrl+0 重置缩放
        zoom_reset_shortcut = QShortcut(QKeySequence("Ctrl+Shift+0"), self)
        zoom_reset_shortcut.activated.connect(self.zoom_manager.resetZoom)
    
    def applyZoom(self, factor):
        """应用整体UI缩放 - 优化版本，保持风格一致性"""
        try:
            print(f"开始应用优化缩放: {factor}")
            
            # 1. 计算缩放后的窗口大小 - 基于标准尺寸
            base_width = 950
            base_height = 650
            new_width = int(base_width * factor)
            new_height = int(base_height * factor)
            
            # 2. 获取屏幕大小，确保窗口不超出屏幕
            screen = QApplication.desktop().screenGeometry()
            max_width = int(screen.width() * 0.9)  # 留出边距
            max_height = int(screen.height() * 0.9)
            
            # 3. 限制窗口大小在合理范围内
            new_width = min(new_width, max_width)
            new_height = min(new_height, max_height)
            
            # 确保最小尺寸
            min_width = 700  # 固定最小宽度
            min_height = 500  # 固定最小高度
            new_width = max(new_width, min_width)
            new_height = max(new_height, min_height)
            
            # 4. 调整窗口大小
            current_size = self.size()
            if abs(current_size.width() - new_width) > 10 or abs(current_size.height() - new_height) > 10:
                self.resize(new_width, new_height)
                print(f"窗口大小调整为: {new_width}x{new_height}")
            
            # 5. 重新居中窗口
            self.centerWindow()
            
            # 6. 应用保持原有风格的缩放样式
            self.applyStyleZoom(factor)
            
            # 7. 调整特定组件的尺寸
            self.adjustComponentSizes(factor)
            
            # 8. 强制更新界面
            self.update()
            QApplication.processEvents()
            
            print(f"优化缩放完成: {factor}, 窗口: {new_width}x{new_height}")
            
        except Exception as e:
            print(f"缩放失败: {e}")
            import traceback
            traceback.print_exc()
    
    def adjustComponentSizes(self, factor):
        """调整特定组件的尺寸以适应缩放"""
        try:
            # 调整结果区域的高度
            if hasattr(self, 'result_group'):
                base_height = 200
                new_height = max(180, min(300, int(base_height * factor)))
                self.result_group.setMinimumHeight(new_height)
                self.result_group.setMaximumHeight(new_height + 60)
            
            # 不再强制设置配置转换区域的固定高度，让其自适应内容
            # 配置转换区域现在使用滚动区域，会自动适应内容
            
            # 调整滚动区域
            if hasattr(self, 'result_scroll_area'):
                base_height = 120
                new_height = max(100, min(200, int(base_height * factor)))
                self.result_scroll_area.setMinimumHeight(new_height)
            
            # 调整分割器的最小尺寸
            if hasattr(self, 'content_splitter'):
                # 根据缩放调整左右面板的最小宽度
                left_min_width = max(400, int(450 * factor))
                right_min_width = max(250, int(300 * factor))
                
                # 获取分割器中的子控件并设置最小宽度
                if self.content_splitter.count() >= 2:
                    left_widget = self.content_splitter.widget(0)
                    right_widget = self.content_splitter.widget(1)
                    if left_widget:
                        left_widget.setMinimumWidth(left_min_width)
                    if right_widget:
                        right_widget.setMinimumWidth(right_min_width)
                self.result_scroll_area.setMaximumHeight(new_height + 80)
            
            # 调整按钮大小
            buttons = self.findChildren(QPushButton)
            for button in buttons:
                if button.objectName() == "processButton":
                    base_height = 40
                    new_height = max(30, min(50, int(base_height * factor)))
                    button.setMinimumHeight(new_height)
                else:
                    base_height = 32
                    new_height = max(25, min(40, int(base_height * factor)))
                    button.setMinimumHeight(new_height)
            
            # 调整组合框大小
            combos = self.findChildren(QComboBox)
            for combo in combos:
                base_height = 28
                new_height = max(24, min(35, int(base_height * factor)))
                combo.setMinimumHeight(new_height)
            
            print(f"组件尺寸调整完成: 缩放因子 {factor}")
            
        except Exception as e:
            print(f"组件尺寸调整失败: {e}")
    
    def applyStyleZoom(self, factor):
        """应用样式缩放，保持原有UI风格，只调整尺寸"""
        try:
            # 1. 读取原始样式文件，保持原有风格
            original_style = ""
            theme = 'light'
            
            # 获取当前主题设置
            if os.path.exists('config.json'):
                try:
                    with open('config.json', 'r', encoding='utf-8') as f:
                        config = json.load(f)
                        theme = config.get('theme', 'light')
                except:
                    pass
            
            # 读取对应的样式文件
            style_file = "style_dark.qss" if theme == 'dark' else "style.qss"
            
            if os.path.exists(style_file):
                try:
                    with open(style_file, "r", encoding="utf-8") as f:
                        original_style = f.read()
                    print(f"成功读取样式文件: {style_file}")
                except Exception as e:
                    print(f"读取样式文件失败: {e}")
                    original_style = ""
            else:
                print(f"样式文件不存在: {style_file}")
            
            # 2. 计算缩放参数
            base_font_size = 9
            scaled_font_size = max(8, int(base_font_size * factor))
            
            # 只添加尺寸缩放的样式，不改变原有的颜色和风格
            zoom_adjustments = f"""
            /* === 缩放尺寸调整 === */
        QWidget {{
                font-size: {scaled_font_size}px;
        }}
        
        /* 标题缩放 */
        #titleLabel {{
            font-size: {max(16, int(22 * factor))}px;
        }}
        
        #subtitleLabel {{
            font-size: {max(10, int(14 * factor))}px;
        }}
        
            /* 按钮尺寸缩放 */
        QPushButton {{
            min-height: {max(20, int(30 * factor))}px;
            padding: {max(4, int(8 * factor))}px {max(6, int(12 * factor))}px;
            font-size: {max(8, int(10 * factor))}px;
        }}
        
        #processButton {{
            min-height: {max(25, int(40 * factor))}px;
                font-size: {max(9, int(12 * factor))}px;
        }}
        
            /* 组合框尺寸缩放 */
        QComboBox {{
                min-height: {max(18, int(26 * factor))}px;
                padding: {max(3, int(6 * factor))}px {max(4, int(8 * factor))}px;
                font-size: {scaled_font_size}px;
            }}
            
            QLineEdit {{
            padding: {max(4, int(8 * factor))}px;
                font-size: {scaled_font_size}px;
        }}
        
            /* 分组框尺寸缩放 */
        QGroupBox {{
            font-size: {max(9, int(11 * factor))}px;
                padding-top: {max(8, int(15 * factor))}px;
                margin-top: {max(6, int(10 * factor))}px;
        }}
        
            QGroupBox::title {{
                padding: 0 {max(3, int(5 * factor))}px 0 {max(3, int(5 * factor))}px;
        }}
        
            /* 文本区域尺寸缩放 */
        QTextEdit {{
                font-size: {scaled_font_size}px;
                padding: {max(6, int(10 * factor))}px;
            }}
            
            QLabel {{
                font-size: {scaled_font_size}px;
            }}
            
            /* 进度条尺寸缩放 */
        QProgressBar {{
                height: {max(6, int(10 * factor))}px;
            margin: {max(4, int(8 * factor))}px 0;
        }}
        
            /* 滚动条尺寸缩放 */
            QScrollBar:vertical {{
                width: {max(8, int(12 * factor))}px;
            }}
            
            QScrollBar::handle:vertical {{
                min-height: {max(10, int(20 * factor))}px;
            }}
            
            /* 标签页尺寸缩放 */
            QTabBar::tab {{
                padding: {max(4, int(8 * factor))}px {max(6, int(12 * factor))}px;
                font-size: {scaled_font_size}px;
            }}
            
            /* 特殊区域尺寸缩放 */
        #dropAreaLabel {{
            padding: {max(15, int(25 * factor))}px;
                font-size: {max(9, int(12 * factor))}px;
            }}
            
            #statusLabel {{
                font-size: {scaled_font_size}px;
                padding: {max(3, int(6 * factor))}px;
            }}
            
            #resultLabel {{
                font-size: {max(10, int(12 * factor))}px;
            }}
            """
            
            # 3. 组合原始样式和缩放调整
            if original_style:
                # 如果有原始样式，将缩放调整附加到原样式后面
                combined_style = original_style + "\n" + zoom_adjustments
            else:
                # 如果没有原始样式，只使用缩放调整
                combined_style = zoom_adjustments
            
            # 4. 应用组合后的样式
            self.setStyleSheet(combined_style)
            
            # 5. 强制更新界面
            self.update()
            QApplication.processEvents()
            
            print(f"缩放样式应用成功: {factor}, 字体: {scaled_font_size}px, 保持原有风格")
            
        except Exception as e:
            print(f"样式缩放失败: {e}")
            import traceback
            traceback.print_exc()
            
            # 备用方案：只调整字体大小
            try:
                font = QApplication.font()
                font.setPointSize(max(8, int(9 * factor)))
                QApplication.setFont(font)
                print("使用备用字体缩放方案")
            except Exception as font_error:
                print(f"备用方案也失败: {font_error}")

    def createTitleSection(self):
        layout = QHBoxLayout()
        layout.setSpacing(15)
        
        # 左边留空，实现居中
        layout.addStretch()
        
        # 中央标题区域
        title_container = QVBoxLayout()
        title_container.setSpacing(8)
        
        # 主标题容器（图标+文字）
        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        
        # 应用图标 - 使用媒体播放图标体现视频处理主题
        app_icon = QLabel()
        app_icon.setPixmap(self.style().standardIcon(QStyle.SP_MediaPlay).pixmap(48, 48))
        app_icon.setAlignment(Qt.AlignCenter)
        
        # 主标题
        title_label = QLabel("智能双语视频语音转换系统")
        title_label.setObjectName("titleLabel")
        title_label.setAlignment(Qt.AlignCenter)
        
        title_row.addWidget(app_icon)
        title_row.addWidget(title_label)
        
        # 副标题
        subtitle_label = QLabel("AI-Powered Video Voice Dubbing")
        subtitle_label.setObjectName("subtitleLabel")
        subtitle_label.setAlignment(Qt.AlignCenter)
        
        title_container.addLayout(title_row)
        title_container.addWidget(subtitle_label)
        
        layout.addLayout(title_container)
        
        # 右边留空，实现居中
        layout.addStretch()
        
        return layout

    def createFileSection(self):
        group = QGroupBox("1. 选择文件")
        group.setObjectName("fileSection")
        layout = QVBoxLayout(group)
        layout.setSpacing(6)  # 减小间距
        layout.setContentsMargins(8, 8, 8, 8)  # 减小边距
        
        # 输入文件（使用自定义组件）
        self.file_input_widget = FileInputWidget()
        self.file_input_widget.pathChanged.connect(self.on_video_path_changed)
        
        # 输出目录 - 简化图标，只保留必要的
        output_layout = QHBoxLayout()
        output_layout.setSpacing(6)  # 减小间距
        
        output_label = QLabel("输出到:")
        output_label.setObjectName("outputLabel")
        
        self.output_path_label = QLabel("<i>尚未选择输出目录</i>")
        self.output_path_label.setObjectName("pathLabel")
        self.output_path_label.setStyleSheet("font-style: italic; color: #6c757d;")
        
        output_btn = QPushButton("浏览")
        output_btn.setIcon(self.style().standardIcon(QStyle.SP_DriveHDIcon))  # 存储设备图标
        output_btn.clicked.connect(self.selectOutputDir)
        
        output_layout.addWidget(output_label)
        output_layout.addWidget(self.output_path_label, 1)
        output_layout.addWidget(output_btn)
        
        layout.addWidget(self.file_input_widget)
        layout.addLayout(output_layout)
        return group

    def createConversionSection(self):
        group = QGroupBox("2. 配置转换")
        group.setObjectName("conversionSection")
        self.conversion_group = group  # 保存引用供缩放使用
        layout = QVBoxLayout(group)
        layout.setSpacing(6)  # 减小间距
        layout.setContentsMargins(8, 8, 8, 8)  # 减小边距
        
        # 创建紧凑的网格布局，不使用滚动区域
        main_grid = QGridLayout()
        main_grid.setSpacing(6)
        main_grid.setVerticalSpacing(6)
        main_grid.setContentsMargins(0, 0, 0, 0)
        
        # 统一的标签样式
        label_style = """
            QLabel {
                color: #333; 
                font-size: 12px; 
                font-weight: 500;
                min-width: 70px;
                background: transparent;
                border: none;
                padding: 1px;
            }
        """
        
        # 第一行：转换类型和输出质量并排
        conversion_label = QLabel("转换类型:")
        conversion_label.setStyleSheet(label_style)
        self.conversion_combo = QComboBox()
        self.conversion_combo.setMinimumHeight(26)
        self.conversion_combo.addItems([
            "智能转换",
            "中文转英文",
            "中文转中文",  
            "英文转中文",
            "英文转英文"
        ])
        
        quality_label = QLabel("输出质量:")
        quality_label.setStyleSheet(label_style)
        self.quality_combo = QComboBox()
        self.quality_combo.setMinimumHeight(26)
        quality_items = ["标准质量", "高质量", "超清质量"]
        self.quality_combo.addItems(quality_items)
        self.quality_combo.setCurrentIndex(1)  # 默认高质量
        
        main_grid.addWidget(conversion_label, 0, 0)
        main_grid.addWidget(self.conversion_combo, 0, 1)
        main_grid.addWidget(quality_label, 0, 2)
        main_grid.addWidget(self.quality_combo, 0, 3)
        
        # 第二行：中文发音人（占满整行）
        voice_cn_label = QLabel("中文发音人:")
        voice_cn_label.setStyleSheet(label_style)
        self.voice_combo_cn = QComboBox()
        self.voice_combo_cn.setMinimumHeight(26)
        voice_cn_items = [
            "xiaoyan (女声·亲和)",
            "aisjiuxu (男声·专业)",
            "aisxping (男声·成熟)",
            "aisjinger (女声·温暖)",
            "aisbabyxu (童声·可爱)"
        ]
        self.voice_combo_cn.addItems(voice_cn_items)

        # 中文发音人试听按钮
        self.voice_preview_cn_btn = QToolButton()
        self.voice_preview_cn_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.voice_preview_cn_btn.setIconSize(QSize(16, 16))
        self.voice_preview_cn_btn.setToolTip("试听当前中文发音人")
        self.voice_preview_cn_btn.setAutoRaise(True)
        self.voice_preview_cn_btn.setFixedSize(24, 24)
        self.voice_preview_cn_btn.clicked.connect(lambda: self.previewVoice('cn'))

        # 中文发音人布局
        voice_cn_layout = QHBoxLayout()
        voice_cn_layout.setContentsMargins(0, 0, 0, 0)
        voice_cn_layout.setSpacing(6)
        voice_cn_layout.addWidget(self.voice_combo_cn)
        voice_cn_layout.addWidget(self.voice_preview_cn_btn)
        voice_cn_layout.addStretch()

        main_grid.addWidget(voice_cn_label, 1, 0)
        main_grid.addLayout(voice_cn_layout, 1, 1, 1, 3)  # 跨3列
        
        # 第三行：英文发音人（占满整行）
        voice_en_label = QLabel("英文发音人:")
        voice_en_label.setStyleSheet(label_style)
        self.voice_combo_en = QComboBox()
        self.voice_combo_en.setMinimumHeight(26)
        voice_en_items = [
            "x4_EnUs_Laura_education (女声·教育)",
            "x4_EnUs_Alex_education (男声·教育)",
            "x4_EnUs_Emma_formal (女声·正式)",
            "x4_EnUs_Chris_formal (男声·正式)"
        ]
        self.voice_combo_en.addItems(voice_en_items)

        # 英文发音人试听按钮
        self.voice_preview_en_btn = QToolButton()
        self.voice_preview_en_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.voice_preview_en_btn.setIconSize(QSize(16, 16))
        self.voice_preview_en_btn.setToolTip("试听当前英文发音人")
        self.voice_preview_en_btn.setAutoRaise(True)
        self.voice_preview_en_btn.setFixedSize(24, 24)
        self.voice_preview_en_btn.clicked.connect(lambda: self.previewVoice('en'))

        # 英文发音人布局
        voice_en_layout = QHBoxLayout()
        voice_en_layout.setContentsMargins(0, 0, 0, 0)
        voice_en_layout.setSpacing(6)
        voice_en_layout.addWidget(self.voice_combo_en)
        voice_en_layout.addWidget(self.voice_preview_en_btn)
        voice_en_layout.addStretch()

        main_grid.addWidget(voice_en_label, 2, 0)
        main_grid.addLayout(voice_en_layout, 2, 1, 1, 3)  # 跨3列
        
        # 第四行：语速和音量控制（占满整行，增加滑块长度）
        speed_label = QLabel("语速:")
        speed_label.setStyleSheet(label_style)
        self.speed_slider = EnhancedSlider(50, 200, 100, 5, "%")
        self.speed_slider.setMinimumWidth(200)  # 大幅增加滑块长度
        
        volume_label = QLabel("音量:")
        volume_label.setStyleSheet(label_style)
        self.volume_slider = EnhancedSlider(0, 100, 80, 5, "%")
        self.volume_slider.setMinimumWidth(200)  # 大幅增加滑块长度
        
        main_grid.addWidget(speed_label, 3, 0)
        main_grid.addWidget(self.speed_slider, 3, 1)
        main_grid.addWidget(volume_label, 3, 2)
        main_grid.addWidget(self.volume_slider, 3, 3)
        
        # 设置列伸缩以充分利用空间
        main_grid.setColumnStretch(0, 0)  # 标签列固定宽度
        main_grid.setColumnStretch(1, 1)  # 第一个控件列可伸缩
        main_grid.setColumnStretch(2, 0)  # 标签列固定宽度
        main_grid.setColumnStretch(3, 1)  # 第二个控件列可伸缩
        
        # 添加网格布局到主布局
        layout.addLayout(main_grid)

        # 新增：字幕设置分组（是否嵌入、模式、样式、预览）
        subtitle_group = QGroupBox("字幕设置")
        subtitle_group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        subtitle_layout = QVBoxLayout(subtitle_group)
        subtitle_layout.setContentsMargins(10, 8, 10, 10)
        subtitle_layout.setSpacing(10)

        self.subtitle_embed_checkbox = QCheckBox("在转换后嵌入字幕")
        self.subtitle_embed_checkbox.setChecked(True)
        header_layout = QGridLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setHorizontalSpacing(12)
        header_layout.setVerticalSpacing(0)
        header_layout.addWidget(self.subtitle_embed_checkbox, 0, 0, 1, 2)

        self.subtitle_mode_label_main = QLabel("嵌入模式:")
        self.subtitle_mode_label_main.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header_layout.addWidget(self.subtitle_mode_label_main, 0, 2)

        self.subtitle_mode_combo_main = QComboBox()
        self.subtitle_mode_combo_main.addItems(["软字幕（可选择）", "硬字幕（烧录到视频）", "不嵌入字幕"])
        self.subtitle_mode_combo_main.setMinimumWidth(200)
        header_layout.addWidget(self.subtitle_mode_combo_main, 0, 3)
        
        # 双语字幕选项（只在选择软字幕或硬字幕时显示）
        # 双语字幕选项（只在选择软字幕或硬字幕时显示）
        # 优化布局：移除单独的标签，将复选框与上方的"嵌入字幕"复选框对齐
        self.bilingual_checkbox = QCheckBox("生成双语字幕（中英文）")
        self.bilingual_checkbox.setChecked(True)
        self.bilingual_checkbox.setToolTip("勾选后将在视频中同时显示中文和英文字幕")
        self.bilingual_checkbox.stateChanged.connect(self.updateSubtitlePreview)
        # 放置在第二行，占据前两列，与上方复选框对齐
        header_layout.addWidget(self.bilingual_checkbox, 1, 0, 1, 2)

        header_layout.setColumnStretch(0, 1)
        header_layout.setColumnStretch(1, 0)
        header_layout.setColumnStretch(2, 0)
        header_layout.setColumnStretch(3, 1)

        subtitle_layout.addLayout(header_layout)

        self.subtitle_style_container = QWidget()
        self.subtitle_style_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        style_layout = QGridLayout(self.subtitle_style_container)
        style_layout.setContentsMargins(0, 0, 0, 0)
        style_layout.setHorizontalSpacing(16)
        style_layout.setVerticalSpacing(10)

        font_label = QLabel("字幕字体:")
        font_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_font_combo = QFontComboBox()
        # 只显示可缩放字体，排除位图字体（如 Terminal, System 等）
        self.subtitle_font_combo.setFontFilters(QFontComboBox.ScalableFonts)
        self.subtitle_font_combo.setMinimumWidth(200)
        self.subtitle_font_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        # 设置默认字体为微软雅黑（中文支持）
        default_font = QFont("Microsoft YaHei")
        if QFontInfo(default_font).family() == "Microsoft YaHei":
            self.subtitle_font_combo.setCurrentFont(default_font)
        else:
            # 备选字体
            for fallback in ["SimHei", "SimSun", "Arial"]:
                fallback_font = QFont(fallback)
                if QFontInfo(fallback_font).family() == fallback:
                    self.subtitle_font_combo.setCurrentFont(fallback_font)
                    break

        size_label = QLabel("字号:")
        size_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_font_size = QSpinBox()
        self.subtitle_font_size.setRange(8, 96)
        self.subtitle_font_size.setValue(20)
        self.subtitle_font_size.setMaximumWidth(120)

        style_layout.addWidget(font_label, 0, 0)
        style_layout.addWidget(self.subtitle_font_combo, 0, 1)
        style_layout.addWidget(size_label, 0, 2)
        style_layout.addWidget(self.subtitle_font_size, 0, 3)

        font_color_label = QLabel("字体颜色:")
        font_color_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_font_color_btn = self._createColorSwatch("#FFFFFF")
        outline_color_label = QLabel("描边颜色:")
        outline_color_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_outline_color_btn = self._createColorSwatch("#000000")

        style_layout.addWidget(font_color_label, 1, 0)
        style_layout.addWidget(self.subtitle_font_color_btn, 1, 1)
        style_layout.addWidget(outline_color_label, 1, 2)
        style_layout.addWidget(self.subtitle_outline_color_btn, 1, 3)

        outline_width_label = QLabel("描边宽度:")
        outline_width_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_outline_width = QSpinBox()
        self.subtitle_outline_width.setRange(0, 10)
        self.subtitle_outline_width.setValue(1)
        self.subtitle_outline_width.setMaximumWidth(120)

        position_label = QLabel("位置:")
        position_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.subtitle_position_combo = QComboBox()
        self.subtitle_position_combo.addItems(["底部居中", "顶部居中", "中部居中", "左下", "右下", "左上", "右上", "左中", "右中"])
        self.subtitle_position_combo.setMinimumWidth(160)

        style_layout.addWidget(outline_width_label, 2, 0)
        style_layout.addWidget(self.subtitle_outline_width, 2, 1)
        style_layout.addWidget(position_label, 2, 2)
        style_layout.addWidget(self.subtitle_position_combo, 2, 3)

        self.subtitle_preview_label = QLabel("启用硬字幕后可实时预览字幕效果")
        self.subtitle_preview_label.setObjectName("subtitlePreviewLabel")
        self.subtitle_preview_label.setAlignment(Qt.AlignCenter)
        self.subtitle_preview_label.setMinimumHeight(150)
        self.subtitle_preview_label.setWordWrap(True)
        self.subtitle_preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.subtitle_preview_label.setStyleSheet("QLabel#subtitlePreviewLabel { background-color: #1f1f1f; border: 1px solid #3a3a3a; border-radius: 6px; color: #f0f0f0; padding: 12px; }")
        self.subtitle_preview_label.installEventFilter(self)
        style_layout.addWidget(self.subtitle_preview_label, 3, 0, 1, 4)

        style_layout.setColumnStretch(1, 1)
        style_layout.setColumnStretch(3, 1)

        subtitle_layout.addWidget(self.subtitle_style_container)
        subtitle_layout.addStretch()

        self.subtitle_font_combo.currentFontChanged.connect(lambda _: self.updateSubtitlePreview())
        self.subtitle_font_size.valueChanged.connect(lambda _: self.updateSubtitlePreview())
        self.subtitle_outline_width.valueChanged.connect(lambda _: self.updateSubtitlePreview())
        self.subtitle_position_combo.currentTextChanged.connect(lambda _: self.updateSubtitlePreview())
        QTimer.singleShot(0, self.updateSubtitlePreview)

        layout.addWidget(subtitle_group)
        layout.addStretch()  # 添加弹性空间
        
        # 连接转换类型变化信号
        self.conversion_combo.currentTextChanged.connect(self.updateVoiceSelection)
        
        # 连接滑块信号
        self.speed_slider.valueChanged.connect(self.onSpeedChanged)
        self.volume_slider.valueChanged.connect(self.onVolumeChanged)

        # 按需显示字幕控件
        def _on_embed_changed():
            self._toggleSubtitleControls()
        def _on_mode_changed():
            self._toggleSubtitleControls()
        self.subtitle_embed_checkbox.stateChanged.connect(_on_embed_changed)
        self.subtitle_mode_combo_main.currentTextChanged.connect(_on_mode_changed)
        self._toggleSubtitleControls()

        return group

    def updateSubtitlePreview(self):
        try:
            if not hasattr(self, 'subtitle_preview_label'):
                return
            if not hasattr(self, 'subtitle_style_container') or not self.subtitle_style_container.isVisible():
                self.subtitle_preview_label.setPixmap(QPixmap())
                self.subtitle_preview_label.setText("启用硬字幕后可实时预览字幕效果")
                return

            # 预览框尺寸
            preview_width = max(400, self.subtitle_preview_label.width())
            preview_height = max(180, self.subtitle_preview_label.height())
            
            # 获取当前视频分辨率（如果已加载视频）
            video_width, video_height = self._getVideoResolution()
            
            # 根据双语字幕选项决定示例文本
            is_bilingual = hasattr(self, 'bilingual_checkbox') and self.bilingual_checkbox.isChecked()
            
            family = self.subtitle_font_combo.currentFont().family() if hasattr(self, 'subtitle_font_combo') else 'Microsoft YaHei'
            size = self.subtitle_font_size.value() if hasattr(self, 'subtitle_font_size') else 24
            font_color = self.subtitle_font_color_btn.property('pickedColor') if hasattr(self, 'subtitle_font_color_btn') else '#FFFFFF'
            outline_color = self.subtitle_outline_color_btn.property('pickedColor') if hasattr(self, 'subtitle_outline_color_btn') else '#000000'
            outline_width = int(self.subtitle_outline_width.value()) if hasattr(self, 'subtitle_outline_width') else 2
            position = self.subtitle_position_combo.currentText() if hasattr(self, 'subtitle_position_combo') else '底部居中'

            pixmap = self._renderSubtitlePreviewPixmap(
                preview_width, preview_height, 
                video_width, video_height,
                family, size, 
                font_color or '#FFFFFF', outline_color or '#000000', 
                outline_width, position, is_bilingual
            )
            if pixmap:
                self.subtitle_preview_label.setPixmap(pixmap)
                self.subtitle_preview_label.setText("")
        except Exception as e:
            print(f"更新字幕预览失败: {e}")
            import traceback
            traceback.print_exc()

    def _getVideoResolution(self):
        """获取当前视频分辨率，默认720p"""
        default_width, default_height = 1280, 720
        
        if hasattr(self, 'video_path') and self.video_path and os.path.exists(self.video_path):
            try:
                import subprocess
                from ffmpeg_config import FFPROBE_CMD
                cmd = [
                    FFPROBE_CMD, "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=width,height",
                    "-of", "csv=s=x:p=0",
                    self.video_path
                ]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    parts = result.stdout.strip().split('x')
                    if len(parts) == 2:
                        return int(parts[0]), int(parts[1])
            except Exception as e:
                print(f"获取视频分辨率失败: {e}")
        
        return default_width, default_height

    def showSubtitlePreview(self):
        try:
            self.updateSubtitlePreview()
            pix = self.subtitle_preview_label.pixmap() if hasattr(self, 'subtitle_preview_label') else None
            if pix and not pix.isNull():
                dialog = QDialog(self)
                dialog.setWindowTitle('字幕预览')
                layout = QVBoxLayout(dialog)
                label = QLabel()
                label.setPixmap(pix.scaled(720, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                layout.addWidget(label)
                dialog.resize(760, 420)
                dialog.exec_()
        except Exception as e:
            print(f"预览失败: {e}")

    def _renderSubtitlePreviewPixmap(self, preview_width, preview_height, video_width, video_height,
                                      family, size, font_color, outline_color, outline_width, 
                                      position, is_bilingual=False):
        """
        渲染字幕预览 - 简化版本，确保所有位置都能正确显示
        
        预览框高度约150px，使用固定边距确保文字完整显示
        """
        try:
            # 调试输出
            print(f"[字幕预览] 位置={position}, 双语={is_bilingual}, 预览尺寸={preview_width}x{preview_height}")
            
            pixmap = QPixmap(preview_width, preview_height)
            gradient = QLinearGradient(0, 0, 0, preview_height)
            gradient.setColorAt(0.0, QColor('#1a1a2e'))
            gradient.setColorAt(1.0, QColor('#0f0f1a'))
            painter = QPainter(pixmap)
            painter.fillRect(pixmap.rect(), gradient)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setRenderHint(QPainter.TextAntialiasing)
            
            # ===== 字体大小计算 =====
            # 预览中使用适中的字号，让用户能看到变化
            scale_factor = preview_height / video_height
            amplify = 2.5
            display_font_size = max(12, int(size * scale_factor * amplify))
            display_outline = max(1, int(outline_width * scale_factor * amplify)) if outline_width > 0 else 0
            
            font = QFont(family, display_font_size)
            font.setStyleStrategy(QFont.PreferAntialias)
            painter.setFont(font)
            metrics = painter.fontMetrics()
            
            # ===== 准备文本 =====
            # 单语时只显示中文，双语时显示中文+英文两行
            if is_bilingual:
                line1 = "示例字幕"
                line2 = "Sample Subtitle"
            else:
                line1 = "示例字幕"  # 单语只显示中文
                line2 = None
            
            line1_width = metrics.horizontalAdvance(line1)
            line2_width = metrics.horizontalAdvance(line2) if line2 else 0
            line_height = metrics.height()
            
            # 行间距
            line_gap = 4
            total_text_height = line_height if not is_bilingual else (line_height * 2 + line_gap)
            
            # ===== 边距设置 =====
            # 固定边距，确保文字与边框有足够距离
            margin = 30  # 上下左右固定15像素边距
            
            # ===== 垂直位置判断 =====
            # 位置选项: "底部居中", "顶部居中", "中部居中", "左下", "右下", "左上", "右上", "左中", "右中"
            pos = position  # 当前位置字符串
            
            # 判断垂直方向
            if '上' in pos or '顶' in pos:
                v_align = 'top'
            elif '下' in pos or '底' in pos:
                v_align = 'bottom'
            else:
                v_align = 'center'
            
            # 判断水平方向
            if '左' in pos:
                h_align = 'left'
            elif '右' in pos:
                h_align = 'right'
            else:
                h_align = 'center'
            
            print(f"[字幕预览] 解析位置: v_align={v_align}, h_align={h_align}")
            
            # ===== 计算Y坐标 =====
            # 可用高度 = 预览高度 - 上边距 - 下边距
            available_height = preview_height - 2 * margin
            
            if v_align == 'top':
                # 顶部对齐：文本块顶部在margin处
                y1 = margin + metrics.ascent()
            elif v_align == 'bottom':
                # 底部对齐：文本块底部在 (preview_height - margin) 处
                y1 = preview_height - margin - total_text_height + metrics.ascent()
            else:
                # 垂直居中
                y1 = margin + (available_height - total_text_height) // 2 + metrics.ascent()
            
            # 第二行Y坐标
            y2 = y1 + line_height + line_gap if is_bilingual else 0
            
            # ===== 计算X坐标 =====
            available_width = preview_width - 2 * margin
            
            if h_align == 'left':
                x1 = margin
                x2 = margin
            elif h_align == 'right':
                x1 = preview_width - margin - line1_width
                x2 = preview_width - margin - line2_width if line2 else 0
            else:
                # 水平居中
                x1 = margin + (available_width - line1_width) // 2
                x2 = margin + (available_width - line2_width) // 2 if line2 else 0
            
            # 确保X不会超出边界
            x1 = max(margin, min(x1, preview_width - margin - line1_width))
            if line2:
                x2 = max(margin, min(x2, preview_width - margin - line2_width))
            
            print(f"[字幕预览] 第一行位置: ({x1}, {y1}), 第二行位置: ({x2}, {y2})")
            
            # ===== 绘制函数 =====
            def draw_text_with_outline(text, x, y):
                # 绘制描边
                if display_outline > 0:
                    painter.setPen(QColor(outline_color))
                    offsets = [(-display_outline, 0), (display_outline, 0), 
                               (0, -display_outline), (0, display_outline)]
                    for dx, dy in offsets:
                        painter.drawText(int(x + dx), int(y + dy), text)
                # 绘制文字
                painter.setPen(QColor(font_color))
                painter.drawText(int(x), int(y), text)
            
            # 绘制第一行
            draw_text_with_outline(line1, x1, y1)
            
            # 绘制第二行（只有双语时才绘制）
            if is_bilingual and line2:
                draw_text_with_outline(line2, x2, y2)
            
            painter.end()
            return pixmap
            
        except Exception as e:
            print(f"绘制字幕预览失败: {e}")
            import traceback
            traceback.print_exc()
            return None

    def _createColorSwatch(self, default_color):
        button = QPushButton()
        button.setObjectName('subtitleColorSwatch')
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(40, 22)
        button.setFocusPolicy(Qt.NoFocus)
        self._applyColorToSwatch(button, default_color)
        button.clicked.connect(lambda _, btn=button: self._onColorSwatchClicked(btn))
        return button

    def _applyColorToSwatch(self, button, color):
        color = QColor(color).name()
        button.setProperty('pickedColor', color)
        button.setStyleSheet(self._colorSwatchStyle(color))

    def _colorSwatchStyle(self, color):
        return (
            "QPushButton#subtitleColorSwatch {"
            f" background-color: {color};"
            " border: 1px solid #5a5a5a;"
            " border-radius: 4px;"
            "}"
            "QPushButton#subtitleColorSwatch:hover { border-color: #8a8a8a; }"
        )

    def _onColorSwatchClicked(self, button):
        current = QColor(button.property('pickedColor') or '#FFFFFF')
        color = QColorDialog.getColor(current, self, "选择颜色")
        if color.isValid():
            self._applyColorToSwatch(button, color.name())
            self.updateSubtitlePreview()

    def _toggleSubtitleControls(self):
        try:
            embed = self.subtitle_embed_checkbox.isChecked() if hasattr(self, 'subtitle_embed_checkbox') else False
            if hasattr(self, 'subtitle_mode_combo_main'):
                self.subtitle_mode_combo_main.setVisible(embed)
            if hasattr(self, 'subtitle_mode_label_main'):
                self.subtitle_mode_label_main.setVisible(embed)
            
            # 控制双语字幕选项的可见性：只有选择软字幕或硬字幕时才显示
            show_bilingual = embed and (self.subtitle_mode_combo_main.currentText() != '不嵌入字幕') if hasattr(self, 'subtitle_mode_combo_main') else False
            if hasattr(self, 'bilingual_checkbox'):
                self.bilingual_checkbox.setVisible(show_bilingual)
            
            show_style = embed and (self.subtitle_mode_combo_main.currentText() == '硬字幕（烧录到视频）') if hasattr(self, 'subtitle_mode_combo_main') else False
            if hasattr(self, 'subtitle_style_container'):
                self.subtitle_style_container.setVisible(show_style)
            if hasattr(self, 'subtitle_preview_label'):
                if show_style:
                    self.subtitle_preview_label.setText("")
                    self.updateSubtitlePreview()
                else:
                    self.subtitle_preview_label.setPixmap(QPixmap())
                    self.subtitle_preview_label.setText("启用硬字幕后可实时预览字幕效果")
        except Exception as e:
            print(f"切换字幕控件可见性失败: {e}")

    def eventFilter(self, obj, event):
        if hasattr(self, 'subtitle_preview_label') and obj == self.subtitle_preview_label and event.type() == QEvent.Resize:
            if hasattr(self, 'subtitle_style_container') and self.subtitle_style_container.isVisible():
                QTimer.singleShot(0, self.updateSubtitlePreview)
        return super().eventFilter(obj, event)
    def updateVoiceSelection(self):
        """根据转换类型更新发音人控件的显示"""
        try:
            conversion_type = self.conversion_combo.currentText()
            
            # 获取表单布局
            if hasattr(self, 'conversion_group'):
                scroll_area = self.conversion_group.findChild(QScrollArea)
                if scroll_area:
                    content_widget = scroll_area.widget()
                    if content_widget:
                        form_layout = content_widget.findChild(QFormLayout)
                        if form_layout:
                            # 遍历表单布局中的行，找到发音人相关的行
                            for i in range(form_layout.rowCount()):
                                label_item = form_layout.itemAt(i, QFormLayout.LabelRole)
                                field_item = form_layout.itemAt(i, QFormLayout.FieldRole)
                                
                                if label_item and field_item:
                                    label_widget = label_item.widget()
                                    field_widget = field_item.widget()
                                    
                                    if isinstance(label_widget, QLabel):
                                        label_text = label_widget.text()
                                        
                                        # 根据转换类型控制发音人行的可见性
                                        if "中文发音人" in label_text:
                                            visible = conversion_type in ["中文转中文", "英文转中文", "智能转换"]
                                            label_widget.setVisible(visible)
                                            field_widget.setVisible(visible)
                                        elif "英文发音人" in label_text:
                                            visible = conversion_type in ["英文转英文", "中文转英文", "智能转换"]
                                            label_widget.setVisible(visible)
                                            field_widget.setVisible(visible)
                                            
        except Exception as e:
            print(f"更新发音人选择失败: {e}")

    def onSpeedChanged(self, value):
        """语速滑块变化处理（数值框已删除）"""
        pass

    def onVolumeChanged(self, value):
        """音量滑块变化处理（数值框已删除）"""
        pass

    def createProgressAndButtonSection(self):
        """创建合并的进度和按钮区域 - 调整高度平衡"""
        group = QGroupBox("3. 进度与控制")
        group.setObjectName("progressButtonSection")
        group.setMinimumHeight(150)  # 减少最小高度
        group.setMaximumHeight(180)  # 设置最大高度
        layout = QVBoxLayout(group)
        layout.setSpacing(5)  # 减小与进度条的间距
        layout.setContentsMargins(10, 10, 10, 10)  # 减小边距
        
        # 第一行：进度条和状态
        progress_container = QWidget()
        progress_layout = QVBoxLayout(progress_container)
        progress_layout.setSpacing(3)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        
        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(24)  # 增加高度
        
        # 状态显示
        self.status_label = QLabel("准备就绪")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setObjectName("statusLabel")
        self.status_label.setFixedHeight(20)  # 增加高度
        self.status_label.setStyleSheet("font-size: 12px; color: #666;")
        
        progress_layout.addWidget(self.progress_bar)
        progress_layout.addWidget(self.status_label)
        
        # 第二行：按钮控制 - 占满左边栏，统一间距
        button_container = QWidget()
        button_layout = QHBoxLayout(button_container)
        button_layout.setSpacing(10)  # 统一按钮间距
        button_layout.setContentsMargins(0, 0, 0, 0)
        
        # 主操作按钮 - 设为弹性按钮
        self.process_btn = QPushButton("开始转换")
        self.process_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
        self.process_btn.setObjectName("processButton")
        self.process_btn.setFixedHeight(35)  # 减小高度
        self.process_btn.clicked.connect(self.startProcessing)
        
        # 停止/暂停按钮
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
        self.stop_btn.setObjectName("stopButton")
        self.stop_btn.setFixedHeight(35)  # 与主按钮保持一致高度
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.toggleProcessing)
        
        # 记录当前处理状态
        self.is_processing = False
        self.is_paused = False
        
        # 其他功能按钮 - 统一高度
        self.preview_btn = QPushButton("预览")
        self.preview_btn.setObjectName("previewButton")
        self.preview_btn.setFixedHeight(35)  # 统一高度
        self.preview_btn.clicked.connect(self.openPreview)
        
        self.settings_btn = QPushButton("设置")
        self.settings_btn.setObjectName("settingsButton")
        self.settings_btn.setFixedHeight(35)  # 统一高度
        self.settings_btn.clicked.connect(self.openSettings)
        
        self.batch_btn = QPushButton("批量")
        self.batch_btn.setObjectName("batchButton")
        self.batch_btn.setFixedHeight(35)  # 统一高度
        self.batch_btn.clicked.connect(self.openBatchProcessor)
        
        # 布局按钮 - 使用弹性布局让按钮占满宽度
        # 主按钮占更大比例
        button_layout.addWidget(self.process_btn, 3)  # 占3份空间
        button_layout.addWidget(self.stop_btn, 2)     # 占2份空间
        button_layout.addWidget(self.preview_btn, 1)  # 占1份空间
        button_layout.addWidget(self.settings_btn, 1) # 占1份空间
        button_layout.addWidget(self.batch_btn, 1)    # 占1份空间
        
        # 添加到主布局
        layout.addWidget(progress_container)
        layout.addWidget(button_container)
        
        return group

    def createResultSection(self):
        """创建结果显示区域 - 平衡设计"""
        group = QGroupBox("4. 处理结果")
        group.setObjectName("resultSection")
        self.result_group = group  # 保存引用供缩放使用
        group.setMinimumHeight(300)  # 增加最小高度
        group.setMaximumHeight(420)  # 增加最大高度
        layout = QVBoxLayout(group)
        layout.setContentsMargins(10, 10, 10, 10)  # 稍微增加边距
        layout.setSpacing(8)  # 稍微增加间距
        
        # 结果显示滚动区域 - 增加可视高度
        self.result_scroll_area = QScrollArea()
        self.result_scroll_area.setWidgetResizable(True)
        self.result_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.result_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.result_scroll_area.setMinimumHeight(220)  # 增加最小可视高度
        self.result_scroll_area.setMaximumHeight(350)  # 增加最大高度
        self.result_scroll_area.setStyleSheet("""
            QScrollArea {
                border: 1px solid #ddd;
                border-radius: 6px;
                background-color: #fafafa;
            }
            QScrollArea > QWidget > QWidget {
                background-color: transparent;
            }
            QScrollBar:vertical {
                background: #f0f0f0;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background: #c0c0c0;
                min-height: 20px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical:hover {
                background: #a0a0a0;
            }
        """)
        
        # 结果内容容器
        result_content_widget = QWidget()
        result_content_layout = QVBoxLayout(result_content_widget)
        result_content_layout.setContentsMargins(8, 8, 8, 8)
        result_content_layout.setSpacing(5)
        
        # 结果文本标签
        self.result_label = QLabel(self.getInitialResultText())
        self.result_label.setWordWrap(True)  # 允许文字换行
        self.result_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)  # 顶部左对齐
        self.result_label.setObjectName("resultLabel")
        self.result_label.setStyleSheet("""
            QLabel#resultLabel {
                padding: 12px;
                border: none;
                border-radius: 6px;
                background-color: #f8f9fa;
                color: #666;
                font-size: 12px;
                line-height: 1.5;
                min-height: 60px;
            }
        """)
        
        # 设置文本可选择（方便复制）
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        
        result_content_layout.addWidget(self.result_label)
        result_content_layout.addStretch()  # 添加弹性空间
        
        # 设置滚动区域的内容
        self.result_scroll_area.setWidget(result_content_widget)
        
        # 按钮区域 - 适当调整高度
        button_container = QWidget()
        button_container.setFixedHeight(36)  # 适当增加按钮区域高度
        button_layout = QHBoxLayout(button_container)
        button_layout.setSpacing(8)  # 增加按钮间距
        button_layout.setContentsMargins(5, 5, 5, 5)  # 增加边距
        
        # 不添加任何按钮，只保留弹性空间
        button_layout.addStretch()  # 弹性空间
        
        # 组装主布局
        layout.addWidget(self.result_scroll_area, 1)  # 滚动区域占主要空间
        layout.addWidget(button_container, 0)  # 按钮区域固定大小
        
        return group
    
    def getInitialResultText(self):
        """获取初始的结果显示文字"""
        if not self.video_path:
            return "📋 请先选择视频文件 ➤ 配置转换参数 ➤ 开始处理"
        else:
            file_name = os.path.basename(self.video_path)
            return f"✅ 已选择文件: {file_name}\n\n📋 配置转换参数后即可开始处理 ➤➤➤"
    
    def updateResultDisplay(self, text, style_type="info"):
        """更新结果显示，支持动态高度适配"""
        try:
            # 检查是否是成功状态且有视频文件
            if style_type == "success" and hasattr(self, 'last_output_path') and self.last_output_path:
                # 创建带可点击链接的文本
                file_name = os.path.basename(self.last_output_path)
                dir_name = os.path.dirname(self.last_output_path)
                try:
                    file_size = os.path.getsize(self.last_output_path) / (1024 * 1024)
                    size_text = f"{file_size:.1f} MB"
                except:
                    size_text = "未知大小"
                
                # 使用 HTML 格式，添加可点击的链接
                html_text = f"""
                <div style="text-align: center;">
                    <h3 style="color: #28a745; margin-bottom: 15px;">✅ 处理成功完成！</h3>
                    
                    <p style="margin: 8px 0;"><strong>📁 输出文件:</strong> {file_name}</p>
                    <p style="margin: 8px 0;"><strong>📂 保存目录:</strong> {dir_name}</p>
                    <p style="margin: 8px 0;"><strong>📏 文件大小:</strong> {size_text}</p>
                    
                    <p style="margin: 15px 0 8px 0;">您可以点击下方按钮打开文件夹，或者</p>
                    <p style="margin: 0;">
                        <a href="play_video" style="color: #0078D7; text-decoration: none; font-weight: bold; font-size: 14px; 
                           padding: 8px 16px; border: 2px solid #0078D7; border-radius: 6px; background: linear-gradient(135deg, #f8f9ff 0%, #e6f2ff 100%);
                           display: inline-block; transition: all 0.3s ease;">
                            🎬 点此播放视频
                        </a>
                    </p>
                </div>
                """
                
                self.result_label.setText(html_text)
                self.result_label.setTextFormat(Qt.RichText)
                self.result_label.setTextInteractionFlags(Qt.TextBrowserInteraction)
                self.result_label.linkActivated.connect(self.onResultLinkClicked)
                
                # 成功样式 - 适配富文本
                style = """
                    QLabel#resultLabel {
                        padding: 15px;
                        border: 2px solid #28a745;
                        border-radius: 8px;
                        background-color: #d4edda;
                        color: #155724;
                        font-size: 12px;
                        line-height: 1.4;
                        min-height: 120px;
                    }
                    QLabel#resultLabel a:hover {
                        background-color: #0078D7 !important;
                        color: white !important;
                        transform: translateY(-1px);
                        box-shadow: 0 4px 8px rgba(0, 120, 215, 0.3);
                    }
                """
            else:
                # 普通文本处理
                self.result_label.setText(text)
                self.result_label.setTextFormat(Qt.PlainText)
                self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
                
                # 根据文本长度动态调整显示样式
                text_length = len(text)
                
                if style_type == "success":
                    # 成功样式
                    style = """
                        QLabel#resultLabel {
                            padding: 12px;
                            border: 2px solid #28a745;
                            border-radius: 8px;
                            background-color: #d4edda;
                            color: #155724;
                            font-size: 12px;
                            line-height: 1.4;
                            min-height: 80px;
                        }
                    """
                elif style_type == "error":
                    # 错误样式
                    style = """
                        QLabel#resultLabel {
                            padding: 12px;
                            border: 2px solid #dc3545;
                            border-radius: 8px;
                            background-color: #f8d7da;
                            color: #721c24;
                            font-size: 12px;
                            line-height: 1.4;
                            min-height: 80px;
                        }
                    """
                elif style_type == "processing":
                    # 处理中样式
                    style = """
                        QLabel#resultLabel {
                            padding: 12px;
                            border: 2px solid #0078D7;
                            border-radius: 8px;
                            background-color: #cce7ff;
                            color: #004085;
                            font-size: 12px;
                            line-height: 1.4;
                            min-height: 60px;
                        }
                    """
                else:
                    # 默认信息样式
                    style = """
                        QLabel#resultLabel {
                            padding: 15px;
                            border: 2px solid #ddd;
                            border-radius: 8px;
                            background-color: #f8f9fa;
                            color: #666;
                            font-size: 13px;
                            line-height: 1.5;
                            min-height: 60px;
                        }
                    """
                
                # 如果文本很长，确保滚动区域可以正确显示
                if text_length > 200:
                    self.result_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
                else:
                    self.result_label.setAlignment(Qt.AlignCenter)
            
            self.result_label.setStyleSheet(style)
                
        except Exception as e:
            print(f"更新结果显示失败: {e}")
    
    def onResultLinkClicked(self, link):
        """处理结果区域的链接点击"""
        if link == "play_video":
            self.playResultVideo()
    
    def createSubtitleSection(self):
        """创建字幕显示区域 - 精简图标使用"""
        group = QGroupBox("字幕展示与编辑")
        group.setObjectName("subtitleSection")
        layout = QVBoxLayout(group)
        layout.setSpacing(8)
        
        # 字幕统计信息栏 - 移除图标
        self.subtitle_stats = QLabel("统计: 等待处理...")
        self.subtitle_stats.setObjectName("subtitleStats")
        self.subtitle_stats.setStyleSheet("""
            QLabel#subtitleStats {
                color: #0078D7; 
                font-size: 12px; 
                font-weight: 600;
                padding: 4px 8px;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(0, 120, 215, 0.1), stop:1 rgba(0, 120, 215, 0.05));
                border-radius: 4px;
                border: 1px solid rgba(0, 120, 215, 0.2);
            }
        """)
        
        # 字幕标签页 - 不使用图标
        self.subtitle_tabs = QTabWidget()
        self.subtitle_tabs.setTabPosition(QTabWidget.North)
        self.subtitle_tabs.setObjectName("subtitleTabs")
        
        # 原始字幕标签页
        original_tab = QWidget()
        original_tab.setObjectName("originalTab")
        original_layout = QVBoxLayout(original_tab)
        original_layout.setContentsMargins(8, 8, 8, 8)
        
        original_info = QLabel("语音识别结果")
        original_info.setStyleSheet("font-weight: bold; color: #28a745; margin-bottom: 5px;")
        
        self.original_subtitle_text = QTextEdit()
        self.original_subtitle_text.setObjectName("originalSubtitleText")
        self.original_subtitle_text.setPlaceholderText(
            "原始字幕将在音频识别完成后显示...\n"
            "支持SRT时间戳格式\n\n"
            "💡 提示：\n"
            "  • 识别完成后可直接在此编辑字幕内容\n"
            "  • 也可以点击上方“上传”按钮导入外部字幕\n"
            "  • 编辑后直接点击“开始转换”即可，无需额外保存"
        )
        self.original_subtitle_text.setReadOnly(False)  # 允许编辑
        self.original_subtitle_text.setMinimumHeight(300)
        
        original_layout.addWidget(original_info)
        original_layout.addWidget(self.original_subtitle_text)
        
        # 转换后字幕标签页
        converted_tab = QWidget()
        converted_tab.setObjectName("convertedTab")
        converted_layout = QVBoxLayout(converted_tab)
        converted_layout.setContentsMargins(8, 8, 8, 8)
        
        converted_info = QLabel("转换翻译结果")
        converted_info.setStyleSheet("font-weight: bold; color: #0078D7; margin-bottom: 5px;")
        
        self.converted_subtitle_text = QTextEdit()
        self.converted_subtitle_text.setObjectName("convertedSubtitleText")
        self.converted_subtitle_text.setPlaceholderText("转换后的字幕将在处理完成后显示...\n包含翻译和时间同步信息")
        self.converted_subtitle_text.setReadOnly(True)
        self.converted_subtitle_text.setMinimumHeight(300)
        
        converted_layout.addWidget(converted_info)
        converted_layout.addWidget(self.converted_subtitle_text)
        
        self.subtitle_tabs.addTab(original_tab, "原始字幕")
        self.subtitle_tabs.addTab(converted_tab, "转换字幕")
        
        # 连接标签页切换信号，动态更新统计信息
        self.subtitle_tabs.currentChanged.connect(self.onSubtitleTabChanged)
        
        # 字幕操作按钮 - 精简设计
        subtitle_buttons = QHBoxLayout()
        subtitle_buttons.setSpacing(8)
        
        # 上传按钮 - 最重要的功能
        self.upload_subtitle_btn = QPushButton("上传")
        self.upload_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogOpenButton))
        self.upload_subtitle_btn.setObjectName("uploadButton")
        self.upload_subtitle_btn.setFixedHeight(32)
        self.upload_subtitle_btn.setFixedWidth(80)
        self.upload_subtitle_btn.setToolTip("上传外部字幕文件(.srt)替代语音识别结果")
        self.upload_subtitle_btn.clicked.connect(self.uploadSubtitle)
        self.upload_subtitle_btn.setStyleSheet("""
            QPushButton#uploadButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #17a2b8, stop:1 #138496);
                color: white;
                border: 2px solid #17a2b8;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton#uploadButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #138496, stop:1 #117a8b);
                border-color: #138496;
            }
        """)
        
        # 导出按钮
        self.export_subtitle_btn = QPushButton("导出")
        self.export_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))
        self.export_subtitle_btn.setObjectName("exportButton")
        self.export_subtitle_btn.setFixedHeight(32)
        self.export_subtitle_btn.setFixedWidth(80)
        self.export_subtitle_btn.setEnabled(False)
        self.export_subtitle_btn.clicked.connect(self.exportSubtitle)
        
        # 清空按钮
        self.clear_subtitle_btn = QPushButton("清空")
        self.clear_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        self.clear_subtitle_btn.setObjectName("clearButton")
        self.clear_subtitle_btn.setFixedHeight(32)
        self.clear_subtitle_btn.setFixedWidth(80)
        self.clear_subtitle_btn.clicked.connect(self.clearSubtitle)
        
        subtitle_buttons.addWidget(self.upload_subtitle_btn)
        subtitle_buttons.addWidget(self.export_subtitle_btn)
        subtitle_buttons.addWidget(self.clear_subtitle_btn)
        subtitle_buttons.addStretch()
        
        layout.addWidget(self.subtitle_stats)
        layout.addWidget(self.subtitle_tabs, 1)
        layout.addLayout(subtitle_buttons)
        return group

    def createMenuBar(self):
        menubar = self.menuBar()
        
        # 文件菜单
        file_menu = menubar.addMenu('文件')
        
        open_action = QAction('打开视频', self)
        open_action.setShortcut('Ctrl+O')
        open_action.triggered.connect(self.openVideoFile)
        file_menu.addAction(open_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction('退出', self)
        exit_action.setShortcut('Ctrl+Q')
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # 工具菜单
        tools_menu = menubar.addMenu('工具')
        
        settings_action = QAction('API 设置', self)
        settings_action.setShortcut('Ctrl+,')
        settings_action.triggered.connect(self.openSettings)
        tools_menu.addAction(settings_action)
        
        batch_action = QAction('批量处理', self)
        batch_action.setShortcut('Ctrl+B')
        batch_action.triggered.connect(self.openBatchProcessor)
        batch_action.setEnabled(True)
        tools_menu.addAction(batch_action)
        
        tools_menu.addSeparator()
        
        preview_action = QAction('预览效果', self)
        preview_action.setShortcut('Ctrl+P')
        preview_action.triggered.connect(self.openPreview)
        tools_menu.addAction(preview_action)
        
        tools_menu.addSeparator()
        
        # 缓存清理功能
        cache_clear_action = QAction('清理音频缓存', self)
        cache_clear_action.triggered.connect(self.clearAudioCache)
        tools_menu.addAction(cache_clear_action)
        
        # 视图菜单 - 修复缩放快捷键
        view_menu = menubar.addMenu('视图')
        
        zoom_menu = view_menu.addMenu('缩放')
        
        zoom_in_action = QAction('放大 (Ctrl+Shift+=)', self)
        zoom_in_action.setShortcut('Ctrl+Shift+=')
        zoom_in_action.triggered.connect(self.zoom_manager.zoomIn)
        zoom_menu.addAction(zoom_in_action)
        
        zoom_out_action = QAction('缩小 (Ctrl+Shift+-)', self)
        zoom_out_action.setShortcut('Ctrl+Shift+-')
        zoom_out_action.triggered.connect(self.zoom_manager.zoomOut)
        zoom_menu.addAction(zoom_out_action)
        
        zoom_reset_action = QAction('重置缩放 (Ctrl+Shift+0)', self)
        zoom_reset_action.setShortcut('Ctrl+Shift+0')
        zoom_reset_action.triggered.connect(self.zoom_manager.resetZoom)
        zoom_menu.addAction(zoom_reset_action)
        
        view_menu.addSeparator()
        
        theme_menu = view_menu.addMenu('主题')
        
        light_theme_action = QAction('浅色主题', self)
        light_theme_action.triggered.connect(lambda: self.switchTheme('light'))
        theme_menu.addAction(light_theme_action)
        
        dark_theme_action = QAction('深色主题', self)
        dark_theme_action.triggered.connect(lambda: self.switchTheme('dark'))
        theme_menu.addAction(dark_theme_action)
        
        # 帮助菜单
        help_menu = menubar.addMenu('帮助')
        
        about_action = QAction('关于', self)
        about_action.triggered.connect(self.showAbout)
        help_menu.addAction(about_action)

    def createStatusBar(self):
        self.statusBar().showMessage("就绪")

    def load_stylesheet(self, filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                self.setStyleSheet(f.read())
        except FileNotFoundError:
            print(f"警告: 样式文件 '{filename}' 未找到。将使用默认样式。")

    @pyqtSlot(str)
    def on_video_path_changed(self, path):
        self.video_path = path
        # 自动设置输出目录为视频所在目录
        if self.video_path and not self.output_path:
            self.output_path = os.path.dirname(self.video_path)
            self.output_path_label.setText(self.output_path)
        
        # 更新结果区域显示文字
        if hasattr(self, 'result_label'):
            self.updateResultDisplay(self.getInitialResultText(), "info")

    def selectOutputDir(self):
        dir_path = QFileDialog.getExistingDirectory(self, "选择输出目录", self.output_path or "")
        if dir_path:
            self.output_path = dir_path
            self.output_path_label.setText(self.output_path)
    
    def openSettings(self):
        # 立即反馈按钮点击
        self.settings_btn.setEnabled(False)
        self.statusBar().showMessage("正在打开设置...", 1000)
        QApplication.processEvents()
        
        try:
            dialog = SettingsDialog(self)
            # 连接配置更新信号
            dialog.configUpdated.connect(self.onConfigUpdated)
            dialog.exec_()
        finally:
            self.settings_btn.setEnabled(True)
            self.statusBar().showMessage("就绪")
    
    def openBatchProcessor(self):
        """打开批量处理对话框"""
        # 立即反馈按钮点击
        self.batch_btn.setEnabled(False)
        self.statusBar().showMessage("正在打开批量处理...", 1000)
        QApplication.processEvents()
        
        try:
            # 创建批量处理对话框并设置配置更新回调
            dialog = batch_processor.BatchProcessDialog(self)
            
            # 连接配置更新信号到批量处理对话框 - 增强版本
            def on_config_updated():
                try:
                    if hasattr(dialog, 'reloadConfigFromMainInterface'):
                        success = dialog.reloadConfigFromMainInterface()
                        if success:
                            print("✅ 批量处理对话框已同步主界面配置")
                            # 显示同步成功的提示
                            if hasattr(dialog, 'statusBar'):
                                dialog.statusBar().showMessage("配置已从主界面同步更新", 3000)
                        else:
                            print("⚠️ 批量处理对话框配置同步失败")
                    else:
                        print("⚠️ 批量处理对话框不支持配置同步")
                except Exception as e:
                    print(f"配置同步时发生错误: {e}")
            
            # 保存回调引用以便在配置更新时调用
            self._batch_dialog_callback = on_config_updated
            
            # 立即执行一次同步，确保打开时就是最新配置
            on_config_updated()
            
            dialog.exec_()
            
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开批量处理窗口失败：{str(e)}")
        finally:
            self.batch_btn.setEnabled(True)
            self.statusBar().showMessage("就绪")
    
    def openVideoFile(self):
        """快捷键打开视频文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "",
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv);;所有文件 (*)"
        )
        if file_path:
            self.file_input_widget.set_path(file_path)
    
    def openPreview(self):
        """预览功能"""
        # 立即反馈按钮点击
        self.preview_btn.setEnabled(False)
        self.statusBar().showMessage("正在加载预览...", 2000)
        QApplication.processEvents()  # 强制处理UI事件
        
        try:
            if not self.video_path:
                QMessageBox.warning(self, "警告", "请先选择视频文件！")
                return
            
            preview_dialog = VideoPreviewDialog(self.video_path, self)
            preview_dialog.exec_()
        finally:
            self.preview_btn.setEnabled(True)
            self.statusBar().showMessage("就绪")
    
    def switchTheme(self, theme):
        """切换主题"""
        if theme == 'dark':
            self.load_stylesheet("style_dark.qss")
        else:
            self.load_stylesheet("style.qss")
        
        # 保存主题设置
        try:
            config = {}
            if os.path.exists('config.json'):
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
            config['theme'] = theme
            with open('config.json', 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"保存主题设置失败: {e}")
    
    def openResultFolder(self):
        """打开输出文件夹"""
        if hasattr(self, 'last_output_path') and self.last_output_path:
            import subprocess
            import platform
            
            # 确保路径存在
            if not os.path.exists(self.last_output_path):
                QMessageBox.warning(self, "错误", f"文件不存在：{self.last_output_path}")
                return
            
            # 获取文件所在目录
            if os.path.isfile(self.last_output_path):
                folder_path = os.path.dirname(self.last_output_path)
            else:
                folder_path = self.last_output_path
            
            # 确保目录存在
            if not os.path.exists(folder_path):
                QMessageBox.warning(self, "错误", f"目录不存在：{folder_path}")
                return
            
            try:
                if platform.system() == 'Windows':
                    # Windows: 使用explorer打开并选中文件
                    if os.path.isfile(self.last_output_path):
                        subprocess.run(['explorer', '/select,', self.last_output_path], check=True)
                    else:
                        subprocess.run(['explorer', folder_path], check=True)
                elif platform.system() == 'Darwin':  # macOS
                    if os.path.isfile(self.last_output_path):
                        subprocess.run(['open', '-R', self.last_output_path], check=True)
                    else:
                        subprocess.run(['open', folder_path], check=True)
                else:  # Linux
                    subprocess.run(['xdg-open', folder_path], check=True)
                    
                print(f"✅ 已打开文件夹: {folder_path}")
                    
            except subprocess.CalledProcessError as e:
                QMessageBox.warning(self, "错误", f"无法打开文件夹：{str(e)}")
            except Exception as e:
                QMessageBox.warning(self, "错误", f"打开文件夹时出错：{str(e)}")
        else:
            QMessageBox.warning(self, "提示", "没有可打开的输出文件夹")
    
    def playResultVideo(self):
        """播放结果视频"""
        if hasattr(self, 'last_output_path') and self.last_output_path:
            import subprocess
            import platform
            
            # 确保文件存在
            if not os.path.exists(self.last_output_path):
                QMessageBox.warning(self, "错误", f"视频文件不存在：{self.last_output_path}")
                return
            
            # 确保是文件而不是目录
            if not os.path.isfile(self.last_output_path):
                QMessageBox.warning(self, "错误", f"指定的路径不是文件：{self.last_output_path}")
                return
            
            try:
                if platform.system() == 'Windows':
                    # Windows: 尝试多种方法播放视频
                    try:
                        # 方法1: 使用os.startfile
                        os.startfile(self.last_output_path)
                        print(f"✅ 已播放视频: {self.last_output_path}")
                    except OSError as e:
                        # 方法2: 如果系统没有关联程序，尝试使用常见的播放器
                        if "找不到应用程序" in str(e) or "No application" in str(e):
                            try:
                                # 尝试使用默认的关联程序
                                subprocess.run(['cmd', '/c', 'start', '', self.last_output_path], check=True, shell=True)
                                print(f"✅ 已使用cmd播放视频: {self.last_output_path}")
                            except subprocess.CalledProcessError:
                                # 最后的备用方案：在文件管理器中显示文件
                                try:
                                    subprocess.run(['explorer', '/select,', self.last_output_path], check=True)
                                    QMessageBox.information(
                                        self, "提示", 
                                        f"无法直接播放视频文件，但已在文件管理器中定位到该文件：\n\n{os.path.basename(self.last_output_path)}\n\n请手动双击播放或安装视频播放器。"
                                    )
                                    print(f"已在文件管理器中定位文件: {self.last_output_path}")
                                except Exception as final_e:
                                    raise Exception(f"所有播放方法都失败: {final_e}")
                        else:
                            raise e
                elif platform.system() == 'Darwin':  # macOS
                    subprocess.run(['open', self.last_output_path], check=True)
                    print(f"✅ 已播放视频: {self.last_output_path}")
                else:  # Linux
                    subprocess.run(['xdg-open', self.last_output_path], check=True)
                print(f"✅ 已播放视频: {self.last_output_path}")
                    
            except Exception as e:
                # 显示详细的错误信息和解决方案
                error_msg = f"""无法播放视频文件：{str(e)}

可能的原因：
1. 系统没有安装视频播放器
2. 没有为MP4文件关联默认播放器
3. 系统权限问题

建议解决方案：
1. 安装VLC、Windows Media Player或其他视频播放器
2. 在Windows设置中为MP4文件设置默认应用
3. 手动在文件管理器中双击播放：
   {self.last_output_path}"""
                
                QMessageBox.warning(self, "无法播放视频", error_msg)
                print(f"播放视频失败: {e}")
        else:
            QMessageBox.warning(self, "提示", "没有可播放的视频文件")
    
    def _updateSubtitleStatsFromContent(self, content):
        """从字幕内容更新统计信息"""
        if not content:
            self.subtitle_stats.setText("统计: 等待处理...")
            return
        
        try:
            import re
            lines = content.strip().split('\n')
            # 统计字幕条数（每3-4行为一条字幕：序号、时间、内容、空行）
            subtitle_count = len([line for line in lines if line.strip().isdigit()])
            
            # 统计字符数（去除时间戳和序号）
            clean_text = re.sub(r'\d+\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}\n', '', content)
            clean_text = re.sub(r'^\d+\n', '', clean_text, flags=re.MULTILINE)
            # 去除所有空白字符（空格、制表符、全角空格等）
            import string
            char_count = len(''.join(clean_text.split()))
            
            self.subtitle_stats.setText(f"统计: {subtitle_count}条字幕, {char_count}字符")
        except Exception as e:
            print(f"统计字幕失败: {e}")
            self.subtitle_stats.setText("统计: 数据解析错误")
    
    def uploadSubtitle(self):
        """上传外部字幕文件"""
        try:
            file_path, _ = QFileDialog.getOpenFileName(
                self,
                "选择字幕文件",
                "",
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
                    
                # 更新UI显示
                self.original_subtitle_text.setPlainText(content)
                
                # 保存外部字幕路径，供处理时使用
                self.external_subtitle_path = file_path
                
                # 更新统计信息
                self._updateSubtitleStatsFromContent(content)
                
                # 提示用户 - 明确编辑指引
                message = (
                    "👍 字幕加载成功！\n\n"
                    "📝 字幕内容已显示在上方文本框中\n"
                    "✅ 您可以直接在文本框中编辑修改\n"
                    "🚀 点击\u201c开始转换\u201d后，将使用您编辑后的字幕\n\n"
                    "🔧 如果在开始处理前上传，将跳过语音识别\n"
                    "🔄 如果在识别后上传，将替换当前字幕"
                )
                QMessageBox.information(self, "成功", message)
                
            except Exception as e:
                QMessageBox.critical(self, "错误", f"读取字幕文件失败: {str(e)}")
                
        except Exception as e:
            print(f"上传字幕失败: {e}")

    def exportSubtitle(self):
        """导出字幕文件"""
        if not hasattr(self, 'last_subtitle_content') or not self.last_subtitle_content:
            QMessageBox.warning(self, "警告", "没有可导出的字幕内容")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存字幕文件", "", "SRT字幕文件 (*.srt);;所有文件 (*)"
        )
        
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(self.last_subtitle_content)
                QMessageBox.information(self, "成功", f"字幕文件已保存到：{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"保存字幕文件失败：{str(e)}")
    
    def clearSubtitle(self):
        """清空字幕显示"""
        self.original_subtitle_text.clear()
        self.converted_subtitle_text.clear()
        if hasattr(self, 'last_subtitle_content'):
            delattr(self, 'last_subtitle_content')
        self.export_subtitle_btn.setEnabled(False)
        self.subtitle_stats.setText("统计: 已清空")
    
    def copySubtitle(self):
        """复制当前标签页的字幕内容"""
        clipboard = QApplication.clipboard()
        current_index = self.subtitle_tabs.currentIndex()
        
        if current_index == 0:  # 原始字幕
            content = self.original_subtitle_text.toPlainText()
            subtitle_type = "原始字幕"
        else:  # 转换后字幕
            content = self.converted_subtitle_text.toPlainText()
            subtitle_type = "转换后字幕"
        
        if content.strip():
            clipboard.setText(content)
            QMessageBox.information(self, "复制成功", f"{subtitle_type}已复制到剪贴板")
        else:
            QMessageBox.warning(self, "提示", f"{subtitle_type}为空，无法复制")
    
    def updateSubtitleStats(self, content, subtitle_type):
        """更新字幕统计信息"""
        if not content:
            return
        
        lines = content.strip().split('\n')
        # 统计字幕条数（每3-4行为一条字幕：序号、时间、内容、空行）
        subtitle_count = len([line for line in lines if line.strip().isdigit()])
        
        # 统计字符数（去除时间戳和序号）
        import re
        clean_text = re.sub(r'\d+\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}\n', '', content)
        clean_text = re.sub(r'^\d+\n', '', clean_text, flags=re.MULTILINE)
        # 去除所有空白字符（空格、制表符、全角空格等）
        char_count = len(''.join(clean_text.split()))
        
        self.subtitle_stats.setText(f"统计: {subtitle_count}条字幕, {char_count}字符 ({subtitle_type})")
    
    def onSubtitleTabChanged(self, index):
        """当字幕标签页切换时，更新统计信息"""
        if index == 0:
            # 原始字幕标签页
            content = self.original_subtitle_text.toPlainText()
            if content and content.strip():
                self.updateSubtitleStats(content, "原始字幕")
            else:
                self.subtitle_stats.setText("统计: 等待处理...")
        elif index == 1:
            # 转换字幕标签页
            content = self.converted_subtitle_text.toPlainText()
            if content and content.strip():
                self.updateSubtitleStats(content, "转换字幕")
            else:
                self.subtitle_stats.setText("统计: 等待转换...")
    
    def clearAudioCache(self):
        """清理音频缓存目录"""
        import shutil
        
        # 获取缓存目录路径
        cache_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio_cache")
        
        if not os.path.exists(cache_dir):
            QMessageBox.information(self, "提示", "音频缓存目录不存在，无需清理。")
            return
        
        # 统计缓存文件数量和大小
        file_count = 0
        total_size = 0
        for f in os.listdir(cache_dir):
            file_path = os.path.join(cache_dir, f)
            if os.path.isfile(file_path):
                file_count += 1
                total_size += os.path.getsize(file_path)
        
        if file_count == 0:
            QMessageBox.information(self, "提示", "音频缓存为空，无需清理。")
            return
        
        # 计算大小显示
        size_mb = total_size / (1024 * 1024)
        
        # 确认对话框
        reply = QMessageBox.question(
            self, 
            "确认清理缓存",
            f"确定要清理音频缓存吗？\n\n"
            f"📁 缓存目录: {cache_dir}\n"
            f"📊 文件数量: {file_count} 个\n"
            f"💾 占用空间: {size_mb:.2f} MB\n\n"
            f"⚠️ 清理后下次转换需要重新合成语音（可能较慢）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            try:
                # 删除缓存目录中的所有文件
                for f in os.listdir(cache_dir):
                    file_path = os.path.join(cache_dir, f)
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                
                QMessageBox.information(
                    self, 
                    "清理完成", 
                    f"✅ 已成功清理 {file_count} 个缓存文件\n💾 释放空间: {size_mb:.2f} MB"
                )
                print(f"🧹 音频缓存已清理: {file_count} 个文件, {size_mb:.2f} MB")
            except Exception as e:
                QMessageBox.critical(self, "清理失败", f"清理缓存时出错: {str(e)}")
                print(f"❌ 清理缓存失败: {e}")
    
    def showAbout(self):
        """显示关于对话框"""
        about_text = """
        <h2>智能双语视频语音转换系统 v1.1</h2>
        <p><b>Video Voice Dubbing System</b></p>
        <p>智能双语视频语音转换系统</p>
        <br>
        <p><b>主要功能：</b></p>
        <ul>
        <li>视频语音识别与转写</li>
        <li>多语言智能翻译</li>
        <li>高质量语音合成</li>
        <li>批量处理支持</li>
        <li>智能音频缓存</li>
        </ul>
        <br>
        <p><b>技术支持：</b></p>
        <p>科大讯飞语音云 | 百度翻译API</p>
        <p>PyQt5 | FFmpeg | MoviePy</p>
        <br>
        <p>© 2025 智能语音转换系统</p>
        """
        QMessageBox.about(self, "关于", about_text)
    
    def loadSavedTheme(self):
        """加载保存的主题设置"""
        try:
            if os.path.exists('config.json'):
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    theme = config.get('theme', 'light')
                    if theme == 'dark':
                        self.load_stylesheet("style_dark.qss")
                    else:
                        self.load_stylesheet("style.qss")
            else:
                self.load_stylesheet("style.qss")
        except Exception as e:
            print(f"加载主题设置失败: {e}")
            self.load_stylesheet("style.qss")
    
    def calculateEstimatedTime(self):
        """
        计算预估处理时间 (优化算法 v2.0)
        基于文件大小、转换类型和字幕模式的加权计算
        
        公式：T_total = T_网络API + T_本地IO + T_视频渲染
        """
        try:
            if not self.video_path or not os.path.exists(self.video_path):
                return "等待文件..."
            
            # 1. 获取基础数据
            file_size_mb = os.path.getsize(self.video_path) / (1024 * 1024)
            
            # 🎯 获取视频时长（优先使用moviepy，失败则按码率估算）
            estimated_minutes = 0
            try:
                from moviepy.editor import VideoFileClip
                with VideoFileClip(self.video_path) as clip:
                    estimated_minutes = clip.duration / 60.0
            except Exception as e:
                print(f"获取视频时长失败: {e}")
                # 按高清视频平均码率估算 (1分钟 ≈ 15MB)
                estimated_minutes = file_size_mb / 15.0
            
            # 获取用户配置
            conversion_type = self.conversion_combo.currentText()
            quality = self.quality_combo.currentText()
            
            # 获取字幕模式
            if hasattr(self, 'subtitle_embed_checkbox') and not self.subtitle_embed_checkbox.isChecked():
                subtitle_mode = '不嵌入字幕'
            elif hasattr(self, 'subtitle_mode_combo_main'):
                subtitle_mode = self.subtitle_mode_combo_main.currentText()
            else:
                subtitle_mode = '硬字幕（烧录到视频）'
            
            # 2. 定义时间系数 (单位：分钟)
            
            # A. 网络API处理时间 (STT + TTS)
            # 语音识别约占时长的 30%，语音合成约占 25%
            api_factor = 0.3 + 0.25  # STT + TTS
            if "翻译" in conversion_type or conversion_type == "智能转换":
                api_factor += 0.05  # 翻译增加5%
            
            api_time = estimated_minutes * api_factor
            
            # B. 基础IO时间 (提取音频 + 文件操作)
            # 每100MB 约需 0.1 分钟
            io_time = (file_size_mb / 100.0) * 0.1
            
            # C. 渲染/编码时间 (关键瓶颈)
            render_time = 0
            if "硬字幕" in subtitle_mode:
                # 硬字幕需要全视频重编码，非常耗时
                # CPU编码通常接近 1:1 实时
                quality_factor = {
                    "标准质量": 0.8,
                    "高质量": 1.0,
                    "超清质量": 1.2
                }.get(quality, 1.0)
                render_time = estimated_minutes * 1.0 * quality_factor
            else:
                # 软字幕或不嵌入，仅需流复制 (ffmpeg copy)
                # 极快，每100MB 约 0.2 分钟
                render_time = (file_size_mb / 100.0) * 0.2
            
            # 3. 计算总时间
            total_minutes = api_time + io_time + render_time
            
            # 加上固定的系统开销 (API握手、加载模型等)
            total_minutes += 0.5
            
            # 📊 合理范围控制
            total_minutes = max(0.5, total_minutes)  # 最少30秒
            
            # 4. 格式化输出
            total_seconds = int(total_minutes * 60)
            
            if total_seconds < 60:
                return f"约 {total_seconds} 秒"
            elif total_seconds < 3600:
                m = total_seconds // 60
                s = total_seconds % 60
                if s > 0:
                    return f"约 {m}分{s}秒"
                else:
                    return f"约 {m}分钟"
            else:
                h = total_seconds // 3600
                m = (total_seconds % 3600) // 60
                return f"约 {h}小时{m}分"

        except Exception as e:
            print(f"估算时间出错: {e}")
            return "约 2-3分钟"
    
    def parseTimeToSeconds(self, time_str):
        """将时间字符串转换为秒数"""
        try:
            total_seconds = 0
            if "小时" in time_str:
                hours = int(time_str.split("小时")[0])
                total_seconds += hours * 3600
                time_str = time_str.split("小时")[1]
            if "分" in time_str:
                minutes = int(time_str.split("分")[0])
                total_seconds += minutes * 60
                time_str = time_str.split("分")[1]
            if "秒" in time_str:
                seconds = int(time_str.split("秒")[0])
                total_seconds += seconds
            return total_seconds
        except:
            return 300  # 默认5分钟
        
    def startProcessing(self):
        # 立即禁用按钮，提供用户反馈
        self.process_btn.setEnabled(False)
        self.process_btn.setText("准备中...")
        QApplication.processEvents()
        
        if not self.video_path or not self.output_path:
            QMessageBox.warning(self, "警告", "请先选择视频文件和输出目录！")
            self.process_btn.setEnabled(True)
            self.process_btn.setText("开始转换")
            return
        
        # 初始化处理状态
        self.is_processing = True
        self.is_paused = False
        
        self.set_controls_enabled(False)
        
        # 计算预估时间
        estimated_time = self.calculateEstimatedTime()
        self.status_label.setText(f"开始处理... 预计需要 {estimated_time}")
        
        # 更新结果显示为处理中状态
        processing_text = f"🔄 正在处理视频文件...\n\n📁 输入: {os.path.basename(self.video_path)}\n⏱️ 预计时间: {estimated_time}\n\n请耐心等待处理完成 ➤➤➤"
        self.updateResultDisplay(processing_text, "processing")
        
        # 恢复按钮文本但保持禁用状态
        self.process_btn.setText("处理中...")
        
        conversion_type = self.conversion_combo.currentText()
        
        # 收集语音参数 - 适配新的滑块组件
        # 从界面读取字幕嵌入与样式（覆盖config.json）
        if hasattr(self, 'subtitle_embed_checkbox'):
            if not self.subtitle_embed_checkbox.isChecked():
                subtitle_mode = '不嵌入字幕'
            else:
                subtitle_mode = self.subtitle_mode_combo_main.currentText()
        else:
            # 兼容旧配置
            try:
                import json
                with open('config.json', 'r', encoding='utf-8') as f:
                    config = json.load(f)
                subtitle_mode = config.get('subtitle_mode', '硬字幕（烧录到视频）')
            except:
                subtitle_mode = '硬字幕（烧录到视频）'
            
        # 根据转换类型选择对应的发音人
        if conversion_type in ["英文转英文", "中文转英文"]:
            voice_type = self.voice_combo_en.currentText().split(' (')[0]
        elif conversion_type in ["中文转中文", "英文转中文"]:
            voice_type = self.voice_combo_cn.currentText().split(' (')[0]
        else:  # 智能转换，传递两种发音人，让ProcessThread动态选择
            voice_type = "auto_detect"  # 特殊标记，表示需要动态选择
        
        # 先定义字幕样式参数
        subtitle_style = None
        if hasattr(self, 'subtitle_font_combo'):
            subtitle_style = {
                'font_family': self.subtitle_font_combo.currentFont().family(),
                'font_size': self.subtitle_font_size.value(),
                'font_color': self.subtitle_font_color_btn.property('pickedColor') or '#FFFFFF',
                'outline_color': self.subtitle_outline_color_btn.property('pickedColor') or '#000000',
                'outline_width': self.subtitle_outline_width.value(),
                'position': self.subtitle_position_combo.currentText(),
            }
        
        # 收集所有参数
        voice_params = {
            'voice_type': voice_type,  # 使用前面已计算的 voice_type
            'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],  # 中文发音人
            'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],  # 英文发音人
            'speed': self.speed_slider.value(),
            'volume': self.volume_slider.value(),
            'subtitle_mode': subtitle_mode,
            'subtitle_style': subtitle_style,
            'generate_bilingual': self.bilingual_checkbox.isChecked() if hasattr(self, 'bilingual_checkbox') else True,
            # 传递可能存在的外部字幕路径
            'external_subtitle_path': getattr(self, 'external_subtitle_path', None),
            # 传递可能已编辑的字幕内容
            'edited_subtitle_content': self.original_subtitle_text.toPlainText() if not self.original_subtitle_text.isReadOnly() and self.original_subtitle_text.toPlainText() else None
        }
        
        # 添加翻译配置
        try:
            import json
            with open('config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            voice_params.update({
                'translation_type': config.get('translation_type', '通用翻译'),
                'translation_domain': config.get('translation_domain', 'it (信息技术)'),
                'baidu_appid': config.get('baidu_appid', ''),
                'baidu_appkey': config.get('baidu_appkey', '')
            })
        except Exception as e:
            print(f"读取翻译配置失败: {e}")
            voice_params.update({
                'translation_type': '通用翻译',
                'translation_domain': 'it (信息技术)',
                'baidu_appid': '',
                'baidu_appkey': ''
            })
        
        self.process_thread = ProcessThread(self.video_path, self.output_path, conversion_type, voice_params)
        self.process_thread.progress.connect(self.update_progress)
        self.process_thread.finished.connect(self.on_process_finished)
        self.process_thread.subtitle_ready.connect(self.on_subtitle_ready)
        self.process_thread.review_required.connect(self.on_review_required)  # 新增：字幕审核信号
        self.process_thread.paused.connect(self.on_process_paused)
        self.process_thread.resumed.connect(self.on_process_resumed)
        self.process_thread.start()
        
        # 设置停止按钮为暂停模式
        self.stop_btn.setText("暂停")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
        
        # 启动倒计时显示
        self.start_time = time.time()
        self.estimated_total_time = self.parseTimeToSeconds(estimated_time)
        
        # 创建定时器用于更新进度显示
        self.progress_timer = QTimer()
        self.progress_timer.timeout.connect(self.updateProgressDisplay)
        self.progress_timer.start(1000)  # 每秒更新一次
    
    def updateProgressDisplay(self):
        """更新进度显示"""
        if not hasattr(self, 'start_time') or not hasattr(self, 'progress_timer'):
            return
            
        if not self.process_thread or not self.process_thread.isRunning():
            if hasattr(self, 'progress_timer') and self.progress_timer.isActive():
                self.progress_timer.stop()
            return
        
        elapsed_time = time.time() - self.start_time
        current_progress = self.progress_bar.value()
        
        if current_progress > 0 and current_progress < 100:
            # 根据当前进度估算剩余时间
            estimated_total = (elapsed_time / current_progress) * 100
            remaining_time = max(0, estimated_total - elapsed_time)
            
            remaining_minutes = int(remaining_time // 60)
            remaining_seconds = int(remaining_time % 60)
            
            if remaining_minutes > 0:
                remaining_text = f"剩余约 {remaining_minutes}分{remaining_seconds}秒"
            else:
                remaining_text = f"剩余约 {remaining_seconds}秒"
            
            # 获取当前状态文本的基础部分
            current_text = self.status_label.text()
            if " (剩余约" in current_text:
                base_text = current_text.split(" (剩余约")[0]
            else:
                base_text = current_text
            
            self.status_label.setText(f"{base_text} ({remaining_text})")
    
    def toggleProcessing(self):
        """切换处理状态：暂停/继续/停止"""
        if not self.process_thread or not self.process_thread.isRunning():
            return
        
        if not self.is_paused:
            # 当前在运行，点击后暂停
            self.pauseProcessing()
        else:
            # 当前暂停，点击后继续
            self.resumeProcessing()
    
    def pauseProcessing(self):
        """暂停处理"""
        if self.process_thread and self.process_thread.isRunning():
            self.process_thread.pause()
            self.is_paused = True
            # 暂停后：停止按钮变成停止，开始按钮变成继续
            self.stop_btn.setText("停止")
            self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
            self.stop_btn.clicked.disconnect()  # 断开暂停逻辑
            self.stop_btn.clicked.connect(self.stopProcessing)  # 连接停止逻辑
            
            self.process_btn.setText("继续")
            self.process_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            self.process_btn.setEnabled(True)
            self.process_btn.clicked.disconnect()  # 断开开始逻辑
            self.process_btn.clicked.connect(self.resumeProcessing)  # 连接继续逻辑
            
            self.status_label.setText("处理已暂停，点击继续按钮恢复")
            
            # 暂停进度定时器
            if hasattr(self, 'progress_timer') and self.progress_timer.isActive():
                self.progress_timer.stop()
    
    def resumeProcessing(self):
        """恢复处理"""
        if self.process_thread and self.process_thread.isRunning():
            self.process_thread.resume()
            self.is_paused = False
            # 恢复后：停止按钮变成暂停，开始按钮恢复禁用
            self.stop_btn.setText("暂停")
            self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
            self.stop_btn.clicked.disconnect()  # 断开停止逻辑
            self.stop_btn.clicked.connect(self.toggleProcessing)  # 连接暂停逻辑
            
            self.process_btn.setText("开始转换")
            self.process_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            self.process_btn.setEnabled(False)
            self.process_btn.clicked.disconnect()  # 断开继续逻辑
            self.process_btn.clicked.connect(self.startProcessing)  # 恢复开始逻辑
            
            self.status_label.setText("处理已恢复...")
            
            # 恢复进度定时器
            if hasattr(self, 'progress_timer'):
                self.progress_timer.start(1000)
    
    def stopProcessing(self):
        """完全停止处理"""
        if self.process_thread and self.process_thread.isRunning():
            self.process_thread.stop()
            self.status_label.setText("正在停止，请稍候...")
            self.stop_btn.setEnabled(False) # 防止重复点击
            self.process_btn.setEnabled(False) # 同时禁用开始按钮
            self.is_paused = False
            
            # 恢复按钮文本和连接
            self.process_btn.setText("开始转换")
            self.process_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            try:
                self.process_btn.clicked.disconnect()
            except:
                pass
            self.process_btn.clicked.connect(self.startProcessing)
            
        # 停止进度定时器
        if hasattr(self, 'progress_timer') and self.progress_timer.isActive():
            self.progress_timer.stop()
    
    @pyqtSlot(int, str)
    def update_progress(self, value, text):
        self.progress_bar.setValue(value)
        
        # 计算剩余时间
        if hasattr(self, 'start_time') and hasattr(self, 'estimated_total_time') and value > 0:
            elapsed_time = time.time() - self.start_time
            if value < 100:
                # 根据进度估算剩余时间
                estimated_remaining = (elapsed_time / value) * (100 - value)
                remaining_minutes = int(estimated_remaining // 60)
                remaining_seconds = int(estimated_remaining % 60)
                
                if remaining_minutes > 0:
                    remaining_text = f" (剩余约 {remaining_minutes}分{remaining_seconds}秒)"
                else:
                    remaining_text = f" (剩余约 {remaining_seconds}秒)"
                
                self.status_label.setText(text + remaining_text)
            else:
                self.status_label.setText(text)
        else:
            self.status_label.setText(text)

    @pyqtSlot(str, str)
    def on_subtitle_ready(self, subtitle_content, subtitle_type):
        """字幕准备就绪回调"""
        try:
            # 处理字幕内容编码问题
            if isinstance(subtitle_content, bytes):
                try:
                    subtitle_content = subtitle_content.decode('utf-8')
                except UnicodeDecodeError:
                    try:
                        subtitle_content = subtitle_content.decode('gbk')
                    except UnicodeDecodeError:
                        subtitle_content = subtitle_content.decode('windows-1252', errors='ignore')
            
            # 清理字幕内容
            cleaned_content = '\n'.join(line.strip() for line in str(subtitle_content).split('\n') if line.strip())
            
            if subtitle_type == "original":
                self.original_subtitle_text.setPlainText(cleaned_content)
                self.subtitle_tabs.setCurrentIndex(0)  # 切换到原始字幕页
                self.updateSubtitleStats(cleaned_content, "原始字幕")
                print(f"原始字幕已显示: {len(cleaned_content)} 字符")
                
                # 滚动到顶部
                cursor = self.original_subtitle_text.textCursor()
                cursor.movePosition(cursor.Start)
                self.original_subtitle_text.setTextCursor(cursor)
                
            elif subtitle_type == "converted":
                self.converted_subtitle_text.setPlainText(cleaned_content)
                self.last_subtitle_content = cleaned_content
                self.export_subtitle_btn.setEnabled(True)
                self.subtitle_tabs.setCurrentIndex(1)  # 切换到转换后字幕页
                self.updateSubtitleStats(cleaned_content, "转换后字幕")
                print(f"转换后字幕已显示: {len(cleaned_content)} 字符")
                
                # 滚动到顶部
                cursor = self.converted_subtitle_text.textCursor()
                cursor.movePosition(cursor.Start)
                self.converted_subtitle_text.setTextCursor(cursor)
                
        except Exception as e:
            print(f"显示字幕时出错: {e}")
            # 显示错误信息
            error_msg = f"字幕显示错误: {str(e)}\n原始内容长度: {len(str(subtitle_content))}"
            if subtitle_type == "original":
                self.original_subtitle_text.setPlainText(error_msg)
            elif subtitle_type == "converted":
                self.converted_subtitle_text.setPlainText(error_msg)

    def on_process_paused(self):
        """处理暂停回调"""
        print("✏️ 处理已暂停")
    
    def on_process_resumed(self):
        """处理恢复回调"""
        print("▶️ 处理已恢复")
    
    def on_review_required(self):
        """字幕审核请求回调 - 非阻塞式流程让用户编辑字幕"""
        print("📝 进入字幕审核模式")
        
        # 切换到字幕标签页
        self.subtitle_tabs.setCurrentIndex(0)  # 原始字幕标签
        
        # 允许编辑原始字幕
        self.original_subtitle_text.setReadOnly(False)
        self.original_subtitle_text.setStyleSheet("""
            QTextEdit {
                background-color: #fffde7;  /* 淡黄色背景提示可编辑 */
                border: 2px solid #ffc107;
            }
        """)
        
        # 更新结果显示区提示用户
        self.updateResultDisplay(
            "✏️ **语音识别完成！**\n\n"
            "请在左侧「原始字幕」区域检查并编辑识别结果。\n\n"
            "• 您可以直接修改识别错误的文字\n"
            "• 编辑完成后，点击下方「继续」按钮进行下一步\n"
            "• 点击「取消」可终止处理",
            "info"
        )
        
        # 把停止按钮改成「继续」按钮
        self.stop_btn.setText("✓ 继续")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogApplyButton))
        self.stop_btn.setStyleSheet("QPushButton { background-color: #4CAF50; color: white; font-weight: bold; }")
        
        # 断开原有连接，连接到继续处理函数
        try:
            self.stop_btn.clicked.disconnect()
        except:
            pass
        self.stop_btn.clicked.connect(self._continueAfterReview)
        
        # 添加取消按钮功能 (使用处理按钮作为取消)
        self.process_btn.setEnabled(True)
        self.process_btn.setText("✕ 取消")
        self.process_btn.setStyleSheet("QPushButton { background-color: #f44336; color: white; }")
        try:
            self.process_btn.clicked.disconnect()
        except:
            pass
        self.process_btn.clicked.connect(self._cancelReview)
    
    def _continueAfterReview(self):
        """用户确认字幕后继续处理"""
        # 获取可能已编辑的内容
        edited_content = self.original_subtitle_text.toPlainText()
        
        # 恢复只读状态和样式
        self.original_subtitle_text.setReadOnly(True)
        self.original_subtitle_text.setStyleSheet("")
        
        # 恢复按钮状态
        self.stop_btn.setText("暂停")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
        self.stop_btn.setStyleSheet("")
        try:
            self.stop_btn.clicked.disconnect()
        except:
            pass
        self.stop_btn.clicked.connect(self.toggleProcessing)
        
        self.process_btn.setEnabled(False)
        self.process_btn.setText("处理中...")
        self.process_btn.setStyleSheet("")
        
        # 更新状态
        self.updateResultDisplay("▶️ 正在继续处理...", "processing")
        
        # 继续处理
        if hasattr(self, 'process_thread') and self.process_thread:
            self.process_thread.continue_after_review(edited_content)
    
    def _cancelReview(self):
        """用户取消字幕审核"""
        # 恢复只读状态和样式
        self.original_subtitle_text.setReadOnly(True)
        self.original_subtitle_text.setStyleSheet("")
        
        # 恢复按钮
        self.stop_btn.setText("暂停")
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPause))
        self.stop_btn.setStyleSheet("")
        try:
            self.stop_btn.clicked.disconnect()
        except:
            pass
        self.stop_btn.clicked.connect(self.toggleProcessing)
        
        self.process_btn.setText("开始转换")
        self.process_btn.setStyleSheet("")
        try:
            self.process_btn.clicked.disconnect()
        except:
            pass
        self.process_btn.clicked.connect(self.startProcessing)
        
        # 停止处理
        self.stopProcessing()
    
    def getVideoDuration(self, video_path):
        """获取视频时长（秒）
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            tuple: (时长秒数, 格式化的时长字符串)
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
                
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, encoding='utf-8', errors='replace')
                if result.returncode == 0:
                    data = json.loads(result.stdout)
                    duration_seconds = float(data.get('format', {}).get('duration', 0))
                    
                    if duration_seconds > 0:
                        return duration_seconds, self.formatDuration(duration_seconds)
            
        except Exception as e:
            print(f"FFprobe获取视频时长失败: {e}")
        
        # 方法2：使用 MoviePy 作为备选
        try:
            from moviepy.editor import VideoFileClip
            clip = VideoFileClip(video_path)
            duration_seconds = clip.duration
            clip.close()
            
            if duration_seconds > 0:
                return duration_seconds, self.formatDuration(duration_seconds)
                
        except Exception as e:
            print(f"MoviePy获取视频时长失败: {e}")
        
        return 0, "未知"
    
    def formatDuration(self, seconds):
        """格式化时长为可读字符串
        
        Args:
            seconds: 秒数
            
        Returns:
            格式化的时长字符串
        """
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

    @pyqtSlot(bool, str)
    def on_process_finished(self, success, message):
        # 停止进度定时器
        if hasattr(self, 'progress_timer') and self.progress_timer.isActive():
            self.progress_timer.stop()
        
        # 计算处理耗时
        elapsed_time = 0
        elapsed_text = "未知"
        if hasattr(self, 'start_time'):
            elapsed_time = time.time() - self.start_time
            elapsed_text = self.formatDuration(elapsed_time)
            
        # 重置处理状态
        self.is_processing = False
        self.is_paused = False
            
        self.set_controls_enabled(True)
        
        if success:
            # message现在是文件路径
            self.last_output_path = message
            
            # 获取视频时长
            video_duration = 0
            video_duration_text = "未知"
            if hasattr(self, 'video_path') and self.video_path:
                video_duration, video_duration_text = self.getVideoDuration(self.video_path)
            
            # 获取文件信息
            try:
                file_size = os.path.getsize(message) / (1024 * 1024)
                file_name = os.path.basename(message)
                dir_name = os.path.dirname(message)
                
                result_text = f"""✅ 处理成功完成！

📁 输出文件: {file_name}
📂 保存目录: {dir_name}
📏 文件大小: {file_size:.1f} MB
🎬 视频时长: {video_duration_text}
⏱️ 处理耗时: {elapsed_text}

"""
            except:
                result_text = f"""✅ 处理成功完成！

📁 输出文件: {message}
🎬 视频时长: {video_duration_text}
⏱️ 处理耗时: {elapsed_text}

"""
            
            self.updateResultDisplay(result_text, "success")
            
            # 🧹 清理中间文件，只保留最终的MP4和SRT
            try:
                if hasattr(self, 'video_path') and self.video_path:
                    video_dir = os.path.dirname(self.video_path)
                    video_filename = os.path.basename(self.video_path)
                    
                    # 获取转换类型并生成转换后缀
                    if hasattr(self, 'conversion_combo'):
                        conversion_type = self.conversion_combo.currentText()
                        conversion_suffix = conversion_type.replace("转", "_to_").replace("中文", "cn").replace("英文", "en")
                        
                        # 使用SubtitlePathManager进行清理
                        path_manager = SubtitlePathManager(video_dir, video_filename)
                        cleanup_result = path_manager.cleanup_intermediate_files(conversion_suffix)
                        
                        if cleanup_result['cleaned_count'] > 0:
                            result_text += f"\n🧹 已清理 {cleanup_result['cleaned_count']} 个中间文件"
            except Exception as cleanup_error:
                print(f"⚠️ 清理中间文件时出错: {cleanup_error}")
            
            # 启用结果操作按钮
            # 按钮已删除，无需启用
            
            # 构建完成弹窗消息
            completion_msg = f"视频处理成功完成！\n\n输出文件：{os.path.basename(message)}\n🎬 视频时长: {video_duration_text}\n⏱️ 处理耗时: {elapsed_text}"
            QMessageBox.information(self, "处理完成", completion_msg)
            self.status_label.setText("处理完成")
        else:
            # 更新结果显示
            self.updateResultDisplay(f"""❌ 处理失败

错误信息: {message}

请检查输入文件和设置，然后重试。如果问题持续存在，请查看控制台输出获取更多详细信息。""", "error")
            
            QMessageBox.critical(self, "处理失败", f"视频处理失败：\n\n{message}")
            self.status_label.setText("处理失败")
        
        self.process_thread = None


    def set_controls_enabled(self, enabled):
        """统一设置控件的可用状态"""
        self.process_btn.setEnabled(enabled)
        self.stop_btn.setEnabled(not enabled)
        
        # 恢复处理按钮文本和连接
        if enabled:
            self.process_btn.setText("开始转换")
            self.process_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
            # 重新连接开始逻辑（处理完成后可能被断开）
            try:
                self.process_btn.clicked.disconnect()
            except:
                pass
            self.process_btn.clicked.connect(self.startProcessing)
            
            # 重置停止按钮
            self.stop_btn.setText("停止")
            self.stop_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaStop))
            try:
                self.stop_btn.clicked.disconnect()
            except:
                pass
            self.stop_btn.clicked.connect(self.toggleProcessing)
        
        self.file_input_widget.setEnabled(enabled)
        self.conversion_combo.setEnabled(enabled)
        self.voice_combo_cn.setEnabled(enabled)
        self.voice_combo_en.setEnabled(enabled)
        self.speed_slider.setEnabled(enabled)
        self.volume_slider.setEnabled(enabled)
        self.quality_combo.setEnabled(enabled)
        self.menuBar().setEnabled(enabled)

    def resizeEvent(self, event):
        """窗口大小改变时调整布局"""
        super().resizeEvent(event)
        # 根据窗口大小动态调整边距
        if hasattr(self, 'centralWidget'):
            layout = self.centralWidget().layout()
            if layout:
                base_margin = max(10, min(30, self.width() // 40))
                layout.setContentsMargins(base_margin, base_margin, base_margin, base_margin)
    
    def closeEvent(self, event):
        """关闭窗口时，确保线程已停止"""
        if self.process_thread and self.process_thread.isRunning():
            reply = QMessageBox.question(self, '确认退出', 
                                       "处理任务仍在进行中，确定要退出吗？", 
                                       QMessageBox.Yes | QMessageBox.No, 
                                       QMessageBox.No)
            if reply == QMessageBox.Yes:
                self.stopProcessing()
                self.process_thread.wait(5000) # 等待最多5秒
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()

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
            self.voice_preview_worker = batch_processor.VoicePreviewWorker(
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
            if hasattr(self, 'voice_preview_cn_btn'):
                self.voice_preview_cn_btn.setEnabled(True)
                self.voice_preview_cn_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
                self.voice_preview_cn_btn.setText("")
            if hasattr(self, 'voice_preview_en_btn'):
                self.voice_preview_en_btn.setEnabled(True)
                self.voice_preview_en_btn.setIcon(self.style().standardIcon(QStyle.SP_MediaPlay))
                self.voice_preview_en_btn.setText("")
        except:
            pass

    def cleanupPreviewAudio(self, audio_path):
        """清理预览音频文件"""
        try:
            if os.path.exists(audio_path):
                os.remove(audio_path)
        except Exception as e:
            print(f"清理预览音频失败: {e}")

def main():
    # 设置控制台编码为UTF-8，修复乱码问题
    import os
    os.environ['PYTHONIOENCODING'] = 'utf-8'

    # NEW: 启用高DPI缩放，让界面在高清屏上更清晰
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv)

    # 设置应用信息
    app.setApplicationName("智能视频语音转换系统")
    app.setApplicationVersion("1.0")

    # 设置应用程序图标
    try:
        custom_icon = app_icon.create_app_icon()
        app.setWindowIcon(custom_icon)
    except:
        # 备用方案：使用系统图标
        app.setWindowIcon(app.style().standardIcon(QStyle.SP_MediaPlay))

    # NEW: 使用现代字体
    font = QFontDatabase.systemFont(QFontDatabase.GeneralFont)
    app.setFont(font)

    # 检查语音试听功能依赖
    if QT_MULTIMEDIA_AVAILABLE:
        print("✅ 语音试听功能依赖检查通过 (使用Qt多媒体)")
    else:
        print("⚠️ PyQt5.QtMultimedia 不可用，将使用系统默认音频播放器")
        print("语音试听功能仍可正常使用，但需要系统安装音频播放器")

    window = EnhancedMainWindow()
    window.show()

    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
    try:
        custom_icon = app_icon.create_app_icon()
        app.setWindowIcon(custom_icon)
    except:
        # 备用方案：使用系统图标
        app.setWindowIcon(app.style().standardIcon(QStyle.SP_MediaPlay))

    # NEW: 使用现代字体
    font = QFontDatabase.systemFont(QFontDatabase.GeneralFont)
    app.setFont(font)

    # 检查语音试听功能依赖
    if QT_MULTIMEDIA_AVAILABLE:
        print("✅ 语音试听功能依赖检查通过 (使用Qt多媒体)")
    else:
        print("⚠️ PyQt5.QtMultimedia 不可用，将使用系统默认音频播放器")
        print("语音试听功能仍可正常使用，但需要系统安装音频播放器")

    window = EnhancedMainWindow()
    window.show()

    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
 