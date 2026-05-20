# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 1: Kiểm tra GPU                                         ║
# ╚═══════════════════════════════════════════════════════════════╝

import torch
print("PyTorch version:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
print("CUDA device:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "None")
print("CUDA memory:", f"{torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB" if torch.cuda.is_available() else "N/A")

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 2: Cài đặt dependencies GPU                             ║
# ╚═══════════════════════════════════════════════════════════════╝

# Cài neucodec (PyTorch codec cho GPU)
!pip install neucodec

# Cài VieNeu từ PyPI (hoặc có thể clone repo nếu muốn dev)
!pip install vieneu

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 3: Clone repo gốc (tùy chọn — nếu muốn chạy từ source)  ║
# ╚═══════════════════════════════════════════════════════════════╝

!git clone https://github.com/pnnbao97/VieNeu-TTS.git
%cd VieNeu-TTS
# Nếu muốn install từ source:
# !pip install -e .

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 4: Khởi tạo TTS — GPU Highest Quality                   ║
# ╚═══════════════════════════════════════════════════════════════╝

from vieneu import Vieneu

# Cấu hình chất lượng cao nhất — PyTorch backbone + PyTorch codec trên GPU
# Lưu ý: đây là mode "standard" với model v2 (bilingual + voice cloning)
tts = Vieneu(
    mode="standard",
    backbone_repo="pnnbao-ump/VieNeu-TTS-v2",
    backbone_device="cuda",
    codec_repo="neuphonic/neucodec",
    codec_device="cuda",
    gguf_filename=None,  # ← BẮT BUỘC để ép load PyTorch Transformers, không phải GGUF
    emotion="natural",  # hoặc "happy", "sad", "angry", "excited"
)

print("Available preset voices:")
for desc, vid in tts.list_preset_voices():
    print(f"  - {vid}: {desc}")

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 5: Inference — Sử dụng Preset Voice                     ║
# ╚═══════════════════════════════════════════════════════════════╝

# Chọn một giọng có sẵn (ví dụ: "Tuyen")
voice_id = "Tuyen"  # hoặc "XuanVinh", "Bac", v.v.
voice_data = tts.get_preset_voice(voice_id)

text = "Xin chào các bạn, đây là giọng nói tiếng Việt được tổng hợp bằng trí tuệ nhân tạo trên GPU."

audio = tts.infer(
    text=text,
    voice=voice_data,
    temperature=0.7,
    top_k=50,
    max_chars=256,
)

tts.save(audio, "/content/output_preset.wav")
print("Saved: /content/output_preset.wav")

# Phát audio trong Colab
from IPython.display import Audio, display
display(Audio("/content/output_preset.wav"))

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 6: Zero-shot Voice Cloning (tuỳ chọn)                   ║
# ╚═══════════════════════════════════════════════════════════════╝

# Bước 1: Upload file audio reference (3-5 giây) lên Colab
# Từ sidebar Files → Upload, hoặc dùng lệnh wget

# !wget -O /content/reference_voice.wav "<URL_CUA_BAN>"

# Bước 2: Encode reference
# my_voice = tts.encode_reference("/content/reference_voice.wav")

# Bước 3: Inference với giọng đã clone
# audio_cloned = tts.infer(
#     text="Đây là giọng nói được sao chép từ mẫu âm thanh bạn cung cấp.",
#     voice=my_voice,
# )
# tts.save(audio_cloned, "/content/output_cloned.wav")
# display(Audio("/content/output_cloned.wav"))

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 7: Batch Inference — Nhiều đoạn văn bản cùng lúc        ║
# ╚═══════════════════════════════════════════════════════════════╝

texts = [
    "Công nghệ trí tuệ nhân tạo đang thay đổi thế giới.",
    "Tiếng Việt là ngôn ngữ có hơn 90 triệu người sử dụng.",
    "Text-to-Speech giúp nội dung trở nên dễ tiếp cận hơn.",
]

# Sử dụng infer_batch để tận dụng batching trên GPU
batch_audio = tts.infer_batch(
    texts=texts,
    voice=voice_data,
    temperature=0.7,
    top_k=50,
)

for i, wav in enumerate(batch_audio):
    path = f"/content/output_batch_{i:02d}.wav"
    tts.save(wav, path)
    print(f"Saved: {path}")

# ╔═══════════════════════════════════════════════════════════════╗
# ║  CELL 8: Cleanup — Giải phóng GPU memory                      ║
# ╚═══════════════════════════════════════════════════════════════╝

# Khi hoàn tất, đóng model để giải phóng VRAM
tts.close()

import gc
gc.collect()
torch.cuda.empty_cache()
torch.cuda.ipc_collect()
print("GPU memory cleared.")
