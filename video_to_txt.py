# -*- coding: utf-8 -*-
import json
import os
import voice_get_text
import datetime

def load_api_config():
    """从config.json加载API配置"""
    try:
        if os.path.exists('config.json'):
            with open('config.json', 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            appid = config.get('xunfei_appid', 'c9f38a98')
            secret_key = config.get('xunfei_apisecret', 'a8b81c43d2528e7edcd6a826ec31ee19')
            
            return appid, secret_key
        else:
            return 'c9f38a98', 'a8b81c43d2528e7edcd6a826ec31ee19'
            
    except Exception as e:
        print(f"❌ 加载API配置失败: {e}，使用默认配置")
        return 'c9f38a98', 'a8b81c43d2528e7edcd6a826ec31ee19'

def get_format_time(time_long):
    """格式化时间戳"""
    def format_number(num):
        if len(str(num)) > 1:
            return str(num)
        else:
            return "0" + str(num)
    
    myhour = 0
    mysecond = int(time_long / 1000)
    myminute = 0
    mymilsec = 0
    
    if mysecond < 1:
        return "00:00:00,%s" % (time_long)
    else:
        if mysecond > 60:
            myminute = int(mysecond / 60)
            if myminute > 60:
                myhour = int(myminute / 60)
                myminute = myminute - myhour * 60
                mysecond = mysecond - myhour * 3600 - myminute * 60
                mymilsec = time_long - 1000 * (mysecond + myhour * 3600 + myminute * 60)
                return "%s:%s:%s,%s" % (format_number(myhour), format_number(myminute), 
                                      format_number(mysecond), format_number(mymilsec))
            else:
                mysecond = int(mysecond - myminute * 60)
                mymilsec = time_long - 1000 * (mysecond + myminute * 60)
                return "00:%s:%s,%s" % (format_number(myminute), format_number(mysecond), 
                                      format_number(mymilsec))
        else:
            mymilsec = time_long - mysecond * 1000
            return "00:00:%s,%s" % (mysecond, mymilsec)

# ============ 优化3: 句子合并的最大长度限制（根据语言）============
MAX_SEGMENT_LENGTH = {
    'chinese': 40,    # 中文40字
    'english': 80,    # 英文80字符
    'default': 50     # 默认50字符
}

# 超过该静默时长（毫秒）则强制断开，保留原音频停顿，避免后续合成被拉长
HARD_SPLIT_SILENCE_MS = 2000

def is_sentence_boundary(text):
    """
    判断是否是句子结尾（优化3：语义断句检测）
    text: 要检测的文本
    return: True表示是句子边界，不应该再合并
    """
    if not text:
        return False
    
    text = text.strip()
    
    # 中文句子结尾标点
    if text.endswith(('。', '！', '？', '…', '、', '；')):
        return True
    
    # 英文句子结尾（需要排除缩写，长度>3）
    if text.endswith(('.', '!', '?', ';')) and len(text) > 3:
        return True
    
    # 常见的自然停顿词（用于判断是否应该断句）
    pause_words_cn = ['但是', '然后', '所以', '因此', '而且', '另外', '不过', '可是']
    pause_words_en = ['however', 'but', 'so', 'therefore', 'and', 'also', 'moreover']
    
    text_lower = text.lower()
    for word in pause_words_cn + pause_words_en:
        if text_lower.endswith(word):
            return True
    
    return False


# ============ 优化5: 噪音过滤功能 ============
def filter_noise_text(text):
    """
    过滤可能的噪音识别结果
    text: 要过滤的文本
    return: 过滤后的文本，如果是噪音则返回空字符串
    """
    if not text:
        return ""
    
    text_stripped = text.strip()
    
    # 过滤过短的结果（可能是噪音）
    if len(text_stripped) < 2:
        return ""
    
    # 过滤重复字符（"啊啊啊啊"可能是噪音）
    # 如果一个字符串只有1-2个不同的字符，且长度>3，可能是噪音
    unique_chars = set(text_stripped)
    if len(unique_chars) <= 2 and len(text_stripped) > 3:
        # 但要排除正常的重复词，如"哈哈"、"呵呵"
        normal_repeats = ['哈哈', '呵呵', '嘿嘿', '嗯嗯', 'haha', 'hehe']
        if text_stripped.lower() not in normal_repeats:
            return ""
    
    # 过滤常见噪音词
    noise_words = [
        '嗯', '啊', '呃', '额', '哦', '诶', '嘶', '唔',  # 中文语气词
        'um', 'uh', 'er', 'eh', 'hmm', 'umm'  # 英文语气词
    ]
    if text_stripped.lower() in noise_words:
        return ""
    
    # 过滤单个标点符号
    if len(text_stripped) == 1 and not text_stripped.isalnum():
        return ""
    
    return text_stripped


def run(video_path, save_path='./', output_filename=None):
    """
    语音识别主函数 - 优化版
    支持多种音频/视频格式，生成高质量SRT字幕文件
    
    Args:
        video_path: 音频/视频文件路径
        save_path: 输出目录路径
        output_filename: 自定义输出文件名（可选）
    
    Returns:
        生成的字幕文件路径
    """
    try:
        # 从config.json加载API配置
        appid, secret_key = load_api_config()
        
        # 创建API请求对象
        api = voice_get_text.RequestApi(
            appid=appid,
            secret_key=secret_key,
            upload_file_path=video_path
        )
        
        print(f"🎙️ 开始语音识别: {video_path}")
        myresult = api.all_api_request()
        
        # 解析API返回的数据
        data_list = json.loads(myresult['data'])
        
        # ============ 优化5: 应用噪音过滤 ============
        # 清理数据，移除问题字符和噪音
        for item in data_list:
            if 'onebest' in item:
                # 清理文本，移除不必要的字符，但保持原始内容
                text = item['onebest']
                # 移除可能的控制字符，但保持正常的标点符号
                text = ''.join(char for char in text if char.isprintable() or char.isspace())
                # 应用噪音过滤
                text = filter_noise_text(text)
                item['onebest'] = text
        
        # 清理字符串数据
        for d in data_list:
            for key, value in d.items():
                if isinstance(value, str):
                    d[key] = value.strip()

        # 按开始时间排序，避免时间轴乱序引发ASS生成报错
        data_list = sorted(data_list, key=lambda x: int(x.get("bg", 0)))

        # 合并短句子为完整句子，提高翻译质量，并尊重原音频的长间隔
        merged_segments = merge_short_segments(data_list, max_gap_for_merge_ms=HARD_SPLIT_SILENCE_MS)
        # merged_segments = data_list
        
        # 生成SRT格式字幕
        myword = ""
        flag_num = 0
        
        for item in merged_segments:
            try:
                raw_bg = int(item["bg"])
                raw_ed = int(item["ed"])

                # 跳过无效或反向时间轴，避免ASS转换报错
                if raw_ed <= raw_bg:
                    print(f"跳过无效时间片段: start={raw_bg}, end={raw_ed}")
                    continue

                flag_num += 1
                bg = get_format_time(raw_bg)
                ed = get_format_time(raw_ed)
                real_word = item["onebest"]
                
                # 格式化SRT条目
                newword = f"{flag_num}\n{bg} --> {ed}\n{real_word}\n\n"
                myword += newword
                
            except (KeyError, ValueError) as e:
                print(f"处理字幕条目 {flag_num} 时出错: {e}")
                continue
        
        # 确保输出目录存在
        os.makedirs(save_path, exist_ok=True)
        
        # 生成文件路径 - 支持自定义文件名
        if output_filename:
            filename = output_filename
        else:
            # 默认文件名，使用音频文件名作为前缀避免冲突
            audio_name = os.path.splitext(os.path.basename(video_path))[0]
            import re
            clean_name = re.sub(r'[^\w\-_]', '_', audio_name)
            filename = f'{clean_name}_subtitle.srt'
            
        path_file = os.path.join(save_path, filename).replace("\\", "/")
        
        # 使用UTF-8编码写入文件
        with open(path_file, 'w', encoding='utf-8') as f:
            f.write(myword)
        
        print(f'语音识别完成，字幕文件已保存: {path_file}')
        return path_file
        
    except Exception as e:
        print(f"语音识别失败: {e}")
        raise

def merge_short_segments(data_list, max_gap_for_merge_ms=HARD_SPLIT_SILENCE_MS):
    """合并短句子为完整句子，提高翻译质量（优化3：智能语义断句）
    
    增强：遇到超过max_gap_for_merge_ms的长静默时强制断开，保留原音频间隔，
    避免后续TTS合成时整段被拉长。
    """
    if not data_list:
        return data_list
    
    merged_segments = []
    current_segment = None
    
    for item in data_list:
        if 'onebest' not in item or 'bg' not in item or 'ed' not in item:
            continue
            
        text = item['onebest'].strip()
        
        # 跳过空文本或过短的文本
        if not text or len(text) < 2:
            continue
        
        # 如果当前没有段落，开始新段落
        if current_segment is None:
            current_segment = {
                'bg': item['bg'],
                'ed': item['ed'],
                'onebest': text
            }
        else:
            # 检查是否应该合并
            time_gap = int(item['bg']) - int(current_segment['ed'])

            # 大间隔直接断开，确保保留原始静默
            if time_gap >= max_gap_for_merge_ms:
                merged_segments.append(current_segment)
                current_segment = {
                    'bg': item['bg'],
                    'ed': item['ed'],
                    'onebest': text
                }
                continue

            current_text = current_segment['onebest']
            
            # ============ 优化3: 智能合并判断 ============
            # 检测语言类型
            is_chinese = any('\u4e00' <= c <= '\u9fff' for c in current_text + text)
            max_len = MAX_SEGMENT_LENGTH['chinese'] if is_chinese else MAX_SEGMENT_LENGTH['english']
            
            # 改进的合并条件：
            # 1. 时间间隔小于max_gap_for_merge_ms（尊重原音频停顿）
            # 2. 当前段落长度未达到语言相关的最大值
            # 3. 当前段落不是句子结尾（使用is_sentence_boundary判断）
            should_merge = (
                0 <= time_gap < max_gap_for_merge_ms and  # 仅在较短间隔内合并
                len(current_text) < max_len and  # 长度未超限（根据语言）
                not is_sentence_boundary(current_text)  # 不是句子边界（语义检测）
            )
            
            if should_merge:
                # 合并到当前段落
                current_segment['ed'] = item['ed']
                # 智能添加空格或连接
                if current_text and text:
                    # 如果是中文，直接连接；如果是英文，添加空格
                    if is_chinese:
                        current_segment['onebest'] = current_text + text
                    else:
                        current_segment['onebest'] = current_text + ' ' + text
            else:
                # 完成当前段落，开始新段落
                merged_segments.append(current_segment)
                current_segment = {
                    'bg': item['bg'],
                    'ed': item['ed'],
                    'onebest': text
                }
    
    # 添加最后一个段落
    if current_segment is not None:
        merged_segments.append(current_segment)
    
    return merged_segments


# 测试代码
if __name__ == "__main__":
    # 测试用例
    test_audio = "test_audio.wav"
    
    if os.path.exists(test_audio):
        try:
            result = run(test_audio, "./")
            print(f"测试成功: {result}")
        except Exception as e:
            print(f"测试失败: {e}")
    else:
        print("测试音频文件不存在，跳过测试")
