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

# 导入原有功能模块
import video_to_txt
import unified_speech_synthesis
import generateWav
import batch_processor
import app_icon
from utils.path_manager import SubtitlePathManager
from utils.enhanced_slider import EnhancedSlider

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

    def run(self):
        try:
            # 确保输出目录存在
            if not self.path_manager.ensure_directory_exists():
                raise Exception(f"无法创建输出目录: {self.save_path}")
            
            # --- 步骤 1: 提取音频 ---
            if not self._check_pause_state(): return
            self.progress.emit(10, "正在提取音频...")
            
            # 使用路径管理器获取音频文件路径 - 传递自定义文件名
            wav_path = generateWav.run(
                self.video_path,
                self.save_path,
                self.path_manager.get_extracted_audio_filename()
            )
            
            # 验证音频文件是否成功生成
            audio_info = self.path_manager.get_file_info(wav_path)
            if not audio_info['exists']:
                raise FileNotFoundError(f"音频提取失败，文件不存在: {wav_path}")
            
            print(f"音频文件已生成: {wav_path} ({audio_info['size_mb']:.2f}MB)")
            
            # --- 步骤 2: 准备视频流 ---
            if not self._check_pause_state(): return
            self.progress.emit(20, "正在准备视频流...")

            video_info = self.path_manager.get_file_info(self.video_path)
            if not video_info['exists']:
                raise FileNotFoundError(f"视频文件不存在: {self.video_path}")

            print(f"将直接使用原始视频: {self.video_path} ({video_info['size_mb']:.2f}MB)")
            
            # --- 步骤 3: 语音识别 ---
            if not self._check_pause_state(): return
            self.progress.emit(40, "正在识别语音...")
            video_to_txt.run(
                wav_path, 
                self.save_path,
                self.path_manager.get_original_subtitle_filename()
            )
            
            # 读取原始字幕
            subtitle_file = self.path_manager.get_original_subtitle_path()
            original_text, _ = self.file_helper.read_subtitle_file(subtitle_file)
            self.subtitle_ready.emit(original_text, "original")
            
            # 智能转换逻辑
            actual_conversion_type = self.conversion_type
            if self.conversion_type == "智能转换":
                if not self._is_running: return
                self.progress.emit(45, "正在分析语言...")
                detected_lang = self.detectLanguage(original_text)
                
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
            self.progress.emit(60, f"正在进行{actual_conversion_type}...")
            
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
            
            def progress_callback(progress, message):
                if self._is_running:
                    self.progress.emit(progress, message)
            
            generated_video_path = synthesis.process_video(
                self.video_path, subtitle_file, final_video_path,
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
            self.progress.emit(80, "处理字幕...")
            
            # 读取并发送转换后字幕
            if converted_subtitle_file and os.path.exists(converted_subtitle_file):
                converted_text, _ = self.file_helper.read_subtitle_file(converted_subtitle_file)
                self.subtitle_ready.emit(converted_text, "converted")
            else:
                self.subtitle_ready.emit(original_text, "converted")
                converted_subtitle_file = subtitle_file
            
            # 步骤6: 嵌入字幕
            if not self._is_running: return
            self.progress.emit(90, "嵌入字幕到视频...")
            
            if converted_subtitle_file and os.path.exists(converted_subtitle_file):
                # 从语音参数中获取字幕模式，如果没有则使用默认值
                subtitle_mode = self.voice_params.get('subtitle_mode', '硬字幕（烧录到视频）')
                self.embedSubtitles(final_video_path, subtitle_file, converted_subtitle_file, actual_conversion_type, subtitle_mode)
            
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

    def embedSubtitles(self, video_file, original_subtitle_file, converted_subtitle_file=None, conversion_type="英文转英文", subtitle_mode="硬字幕（烧录到视频）"):
        """
        [优化版] 使用优化后的addSrt模块进行字幕嵌入
        - 硬字幕：字幕烧录到视频画面（使用drawtext等方法）
        - 软字幕：字幕作为独立轨道（可在播放器中控制开关）
        - 双语字幕：支持标准语言代码和双语轨道
        """
        import addSrt
        import os
        
        print(f"🎬 字幕嵌入模式: {subtitle_mode}")
        
        # 确定输出文件路径
        video_dir = os.path.dirname(video_file)
        video_name = os.path.splitext(os.path.basename(video_file))[0]
        
        # 检查是否需要双语字幕
        need_bilingual = conversion_type in ["中文转英文", "英文转中文"]
        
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
                        
                    # 复制一份带后缀的视频版本作为备份
                    import shutil
                    shutil.copy2(output_file, bilingual_backup)
                    print(f"📋 双语字幕视频备份已保存: {bilingual_backup}")
                except Exception as e:
                    print(f"⚠️ 双语字幕备份处理失败: {e}")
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
        main_grid.addWidget(voice_cn_label, 1, 0)
        main_grid.addWidget(self.voice_combo_cn, 1, 1, 1, 3)  # 跨3列
        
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
        main_grid.addWidget(voice_en_label, 2, 0)
        main_grid.addWidget(self.voice_combo_en, 2, 1, 1, 3)  # 跨3列
        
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
        sub_grid = QGridLayout(subtitle_group)
        sub_grid.setContentsMargins(6, 6, 6, 6)
        sub_grid.setSpacing(6)

        # 是否嵌入
        self.subtitle_embed_checkbox = QCheckBox("在转换后嵌入字幕")
        self.subtitle_embed_checkbox.setChecked(True)
        # 模式
        self.subtitle_mode_combo_main = QComboBox()
        self.subtitle_mode_combo_main.addItems(["软字幕（可选择）", "硬字幕（烧录到视频）", "不嵌入字幕"])  # 默认软字幕

        # 字体与样式
        self.subtitle_font_combo = QFontComboBox()
        self.subtitle_font_size = QSpinBox()
        self.subtitle_font_size.setRange(8, 96)
        self.subtitle_font_size.setValue(20)

        self.subtitle_font_color_btn = QPushButton("字体颜色")
        self.subtitle_outline_color_btn = QPushButton("描边颜色")
        self.subtitle_outline_width = QSpinBox()
        self.subtitle_outline_width.setRange(0, 10)
        self.subtitle_outline_width.setValue(1)

        self.subtitle_position_combo = QComboBox()
        self.subtitle_position_combo.addItems(["底部居中","顶部居中","中部居中","左下","右下","左上","右上","左中","右中"]) 

        def pick_color(btn):
            color = QColorDialog.getColor(Qt.white, self, "选择颜色")
            if color.isValid():
                qss = f"background-color: {color.name()};"
                btn.setStyleSheet(qss)
                btn.setProperty('pickedColor', color.name())

        self.subtitle_font_color_btn.clicked.connect(lambda: pick_color(self.subtitle_font_color_btn))
        self.subtitle_outline_color_btn.clicked.connect(lambda: pick_color(self.subtitle_outline_color_btn))

        preview_btn = QPushButton("预览字幕效果")
        preview_btn.clicked.connect(self.showSubtitlePreview)

        # 摆放
        row = 0
        sub_grid.addWidget(self.subtitle_embed_checkbox, row, 0, 1, 2)
        sub_grid.addWidget(QLabel("嵌入模式:"), row, 2)
        sub_grid.addWidget(self.subtitle_mode_combo_main, row, 3)
        row += 1
        # 将样式控件放入独立容器，按需显示
        self.subtitle_style_container = QWidget()
        style_layout = QGridLayout(self.subtitle_style_container)
        style_layout.setContentsMargins(0, 0, 0, 0)
        style_layout.setSpacing(6)
        style_row = 0
        style_layout.addWidget(QLabel("字体:"), style_row, 0)
        style_layout.addWidget(self.subtitle_font_combo, style_row, 1)
        style_layout.addWidget(QLabel("字号:"), style_row, 2)
        style_layout.addWidget(self.subtitle_font_size, style_row, 3)
        style_row += 1
        style_layout.addWidget(QLabel("颜色:"), style_row, 0)
        style_layout.addWidget(self.subtitle_font_color_btn, style_row, 1)
        style_layout.addWidget(QLabel("描边颜色:"), style_row, 2)
        style_layout.addWidget(self.subtitle_outline_color_btn, style_row, 3)
        style_row += 1
        style_layout.addWidget(QLabel("描边宽度:"), style_row, 0)
        style_layout.addWidget(self.subtitle_outline_width, style_row, 1)
        style_layout.addWidget(QLabel("位置:"), style_row, 2)
        style_layout.addWidget(self.subtitle_position_combo, style_row, 3)
        style_row += 1
        style_layout.addWidget(preview_btn, style_row, 0, 1, 4)

        sub_grid.addWidget(self.subtitle_style_container, row, 0, 1, 4)
        self.subtitle_style_container.setVisible(False)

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

    def showSubtitlePreview(self):
        try:
            from PyQt5.QtGui import QPainter, QColor, QFont, QPixmap
            from PyQt5.QtWidgets import QDialog, QLabel, QVBoxLayout

            w, h = 640, 360
            pix = QPixmap(w, h)
            pix.fill(QColor('#202020'))
            painter = QPainter(pix)
            # 字体
            family = self.subtitle_font_combo.currentFont().family() if hasattr(self, 'subtitle_font_combo') else 'Sans'
            size = self.subtitle_font_size.value() if hasattr(self, 'subtitle_font_size') else 20
            font = QFont(family, size)
            painter.setFont(font)
            # 颜色与描边
            fg = QColor(self.subtitle_font_color_btn.property('pickedColor') or '#FFFFFF') if hasattr(self, 'subtitle_font_color_btn') else QColor('#FFFFFF')
            outline = QColor(self.subtitle_outline_color_btn.property('pickedColor') or '#000000') if hasattr(self, 'subtitle_outline_color_btn') else QColor('#000000')
            text = "字幕预览 (Sample Preview)"

            # 位置
            pos = self.subtitle_position_combo.currentText() if hasattr(self, 'subtitle_position_combo') else '底部居中'
            metrics = painter.fontMetrics()
            tw = metrics.width(text)
            th = metrics.ascent()

            def xy(position: str):
                if position == '顶部居中':
                    return ( (w - tw)//2, 10 + th)
                if position == '中部居中':
                    return ( (w - tw)//2, h//2 )
                if position == '左下':
                    return ( 10, h - 30 )
                if position == '右下':
                    return ( w - tw - 10, h - 30 )
                if position == '左上':
                    return ( 10, 10 + th )
                if position == '右上':
                    return ( w - tw - 10, 10 + th )
                if position == '左中':
                    return ( 10, h//2 )
                if position == '右中':
                    return ( w - tw - 10, h//2 )
                return ( (w - tw)//2, h - 30 )

            x, y = xy(pos)
            # 简单描边
            painter.setPen(outline)
            for dx in (-1, 1):
                for dy in (-1, 1):
                    painter.drawText(x+dx, y+dy, text)
            painter.setPen(fg)
            painter.drawText(x, y, text)
            painter.end()

            dlg = QDialog(self)
            dlg.setWindowTitle('字幕预览')
            v = QVBoxLayout(dlg)
            lab = QLabel()
            lab.setPixmap(pix)
            v.addWidget(lab)
            dlg.resize(w, h)
            dlg.exec_()
        except Exception as e:
            print(f"预览失败: {e}")

    def _toggleSubtitleControls(self):
        try:
            embed = self.subtitle_embed_checkbox.isChecked() if hasattr(self, 'subtitle_embed_checkbox') else False
            if hasattr(self, 'subtitle_mode_combo_main'):
                self.subtitle_mode_combo_main.setVisible(embed)
            show_style = embed and (self.subtitle_mode_combo_main.currentText() == '硬字幕（烧录到视频）') if hasattr(self, 'subtitle_mode_combo_main') else False
            if hasattr(self, 'subtitle_style_container'):
                self.subtitle_style_container.setVisible(show_style)
        except Exception as e:
            print(f"切换字幕控件可见性失败: {e}")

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
        group.setMinimumHeight(170)  # 增加最小高度
        group.setMaximumHeight(220)  # 增加最大高度
        layout = QVBoxLayout(group)
        layout.setContentsMargins(10, 10, 10, 10)  # 稍微增加边距
        layout.setSpacing(8)  # 稍微增加间距
        
        # 结果显示滚动区域 - 增加可视高度
        self.result_scroll_area = QScrollArea()
        self.result_scroll_area.setWidgetResizable(True)
        self.result_scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.result_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.result_scroll_area.setMinimumHeight(110)  # 增加最小可视高度
        self.result_scroll_area.setMaximumHeight(150)  # 增加最大高度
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
        self.original_subtitle_text.setPlaceholderText("原始字幕将在音频识别完成后显示...\n支持SRT时间戳格式")
        self.original_subtitle_text.setReadOnly(True)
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
        
        # 字幕操作按钮 - 只保留核心操作的图标
        subtitle_buttons = QHBoxLayout()
        subtitle_buttons.setSpacing(10)
        
        self.export_subtitle_btn = QPushButton("导出SRT")
        self.export_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_DialogSaveButton))  # 保存图标
        self.export_subtitle_btn.setObjectName("exportButton")
        self.export_subtitle_btn.setFixedHeight(32)
        self.export_subtitle_btn.setEnabled(False)
        self.export_subtitle_btn.clicked.connect(self.exportSubtitle)
        
        self.copy_subtitle_btn = QPushButton("复制")
        self.copy_subtitle_btn.setObjectName("copyButton")
        self.copy_subtitle_btn.setFixedHeight(32)
        self.copy_subtitle_btn.clicked.connect(self.copySubtitle)
        
        self.clear_subtitle_btn = QPushButton("清空")
        self.clear_subtitle_btn.setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))  # 删除图标
        self.clear_subtitle_btn.setObjectName("clearButton")
        self.clear_subtitle_btn.setFixedHeight(32)
        self.clear_subtitle_btn.clicked.connect(self.clearSubtitle)
        
        self.refresh_subtitle_btn = QPushButton("刷新")
        self.refresh_subtitle_btn.setObjectName("refreshButton")
        self.refresh_subtitle_btn.setFixedHeight(32)
        self.refresh_subtitle_btn.setToolTip("刷新字幕显示")
        
        subtitle_buttons.addWidget(self.export_subtitle_btn)
        subtitle_buttons.addWidget(self.copy_subtitle_btn)
        subtitle_buttons.addWidget(self.clear_subtitle_btn)
        subtitle_buttons.addWidget(self.refresh_subtitle_btn)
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
        char_count = len(clean_text.replace('\n', '').replace(' ', ''))
        
        self.subtitle_stats.setText(f"统计: {subtitle_count}条字幕, {char_count}字符 ({subtitle_type})")
    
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
        """计算预估处理时间（优化并行处理后的乐观版本）
        
        整体公式：总时间 = (文件系数 × 基础时间 + 处理步骤时间) × 并行优化系数 × 质量系数
        """
        try:
            if not self.video_path:
                return "无法估算"
            
            # 获取文件大小和基础信息
            file_size_mb = os.path.getsize(self.video_path) / (1024 * 1024)
            
            # 基础参数
            conversion_type = self.conversion_combo.currentText()
            quality = self.quality_combo.currentText()
            speed = self.speed_slider.value()
            
            # 🎯 核心公式参数
            # 基础时间系数 (分钟/MB) - 经过优化后更乐观
            base_time_per_mb = 0.15  # 原来每MB约0.25分钟，现在优化到0.15分钟
            
            # 文件大小系数 - 对小文件更友好
            if file_size_mb <= 50:
                size_factor = 0.6  # 小文件 50MB以下
            elif file_size_mb <= 150:
                size_factor = 0.8  # 中等文件 50-150MB
            elif file_size_mb <= 300:
                size_factor = 1.0  # 标准文件 150-300MB
            else:
                size_factor = 1.2  # 大文件 300MB以上
            
            # 🚀 并行优化系数 - 考虑新的并行处理能力
            parallel_factor = 0.6  # 语音合成片段并行 + 批处理文件并行，理论加速60%
            
            # 📋 处理步骤时间（分钟）
            steps_time = {
                "解码提取": 0.3,          # 视频解码和音频提取，固定时间
                "语音识别": file_size_mb * 0.05,  # 主要耗时，但API优化后更快
                "文本翻译": 0.2 if "翻译" in conversion_type or conversion_type == "智能转换" else 0,
                "语音合成": file_size_mb * 0.03,  # 并行处理后大幅优化
                "视频编码": file_size_mb * 0.02,  # 编码优化
                "系统开销": 0.5           # 固定系统开销
            }
            
            # 质量系数
            quality_multiplier = {
                "标准质量": 0.75,  # 更乐观的质量影响
                "高质量": 1.0, 
                "超清质量": 1.15   # 降低质量影响
            }.get(quality, 1.0)
            
            # 🧮 应用整体公式
            # 基础时间
            base_time = file_size_mb * base_time_per_mb * size_factor
            
            # 步骤总时间
            total_steps_time = sum(steps_time.values())
            
            # 应用并行优化和质量系数
            total_minutes = (base_time + total_steps_time) * parallel_factor * quality_multiplier
            
            # 🎛️ 微调因子
            # 语速影响（简化）
            if speed > 120:
                total_minutes *= 1.05  # 高速略增加时间
            elif speed < 80:
                total_minutes *= 0.95  # 低速略减少时间
            
            # 转换类型影响
            if conversion_type == "智能转换":
                total_minutes *= 1.1  # 智能转换稍微增加时间
            
            # 📊 合理范围控制 - 更乐观的上下限
            total_minutes = max(0.5, min(30, total_minutes))  # 最少30秒，最多30分钟
            
            # 🎯 格式化显示
            total_seconds = int(total_minutes * 60)
            if total_seconds < 60:
                return f"{total_seconds}秒"
            elif total_seconds < 3600:
                minutes = total_seconds // 60
                seconds = total_seconds % 60
                if seconds > 0:
                    return f"{minutes}分{seconds}秒"
                else:
                    return f"{minutes}分钟"
            else:
                hours = total_seconds // 3600
                minutes = (total_seconds % 3600) // 60
                return f"{hours}小时{minutes}分钟"
                
        except Exception as e:
            print(f"计算预估时间失败: {e}")
            return "2-8分钟"  # 更乐观的默认估计
    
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
        
        voice_params = {
            'voice_type': voice_type,
            'voice_type_cn': self.voice_combo_cn.currentText().split(' (')[0],
            'voice_type_en': self.voice_combo_en.currentText().split(' (')[0],
            'speed': self.speed_slider.value(),
            'volume': self.volume_slider.value(),
            'quality': self.quality_combo.currentText(),
            'subtitle_mode': subtitle_mode
        }

        # 字幕样式参数（仅在界面存在时添加）
        if hasattr(self, 'subtitle_font_combo'):
            style_opts = {
                'font_family': self.subtitle_font_combo.currentFont().family(),
                'font_size': self.subtitle_font_size.value(),
                'font_color': self.subtitle_font_color_btn.property('pickedColor') or '#FFFFFF',
                'outline_color': self.subtitle_outline_color_btn.property('pickedColor') or '#000000',
                'outline_width': self.subtitle_outline_width.value(),
                'position': self.subtitle_position_combo.currentText(),
            }
            voice_params['subtitle_style'] = style_opts
        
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

    @pyqtSlot(bool, str)
    def on_process_finished(self, success, message):
        # 停止进度定时器
        if hasattr(self, 'progress_timer') and self.progress_timer.isActive():
            self.progress_timer.stop()
            
        # 重置处理状态
        self.is_processing = False
        self.is_paused = False
            
        self.set_controls_enabled(True)
        
        if success:
            # message现在是文件路径
            self.last_output_path = message
            
            # 获取文件信息
            try:
                file_size = os.path.getsize(message) / (1024 * 1024)
                file_name = os.path.basename(message)
                dir_name = os.path.dirname(message)
                
                result_text = f"""✅ 处理成功完成！

📁 输出文件: {file_name}
📂 保存目录: {dir_name}
📏 文件大小: {file_size:.1f} MB

"""
            except:
                result_text = f"""✅ 处理成功完成！

📁 输出文件: {message}

"""
            
            self.updateResultDisplay(result_text, "success")
            
            # 启用结果操作按钮
            # 按钮已删除，无需启用
            
            QMessageBox.information(self, "处理完成", f"视频处理成功完成！\n\n输出文件：{os.path.basename(message)}")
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

    window = EnhancedMainWindow()
    window.show()
    
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
 