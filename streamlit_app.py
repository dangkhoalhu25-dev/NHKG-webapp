import base64
import html
import io
import threading
import time
from datetime import datetime, timedelta, timezone

import requests
import streamlit as st
from PIL import Image, ImageOps
from google import genai
from google.genai import types

# ==========================================
# 1. CẤU HÌNH TRANG & ĐỒ HỌA GIAO DIỆN (CSS)
# ==========================================
st.set_page_config(
    page_title="Trợ lý N.H.K.G - Trường Đại học Lạc Hồng",
    page_icon="🏗️",
    layout="wide",
)

st.markdown(
    """<style>
.hero-banner {
    background:
        linear-gradient(rgba(255,255,255,0.06) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.06) 1px, transparent 1px),
        linear-gradient(135deg, #0b2545 0%, #134074 55%, #1d5b9e 100%);
    background-size: 24px 24px, 24px 24px, 100% 100%;
    border-radius: 16px;
    padding: 22px 26px;
    color: #ffffff;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
    margin-bottom: 18px;
    box-shadow: 0 8px 24px rgba(11, 37, 69, 0.18);
    border: 1px solid rgba(255, 255, 255, 0.14);
}
.hero-badge {
    display: inline-block;
    background: rgba(245, 158, 11, 0.22);
    border: 1px solid #f59e0b;
    color: #fde68a;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.6px;
    padding: 4px 10px;
    border-radius: 999px;
    margin-bottom: 8px;
    text-transform: uppercase;
}
.hero-title {
    font-size: 26px;
    font-weight: 800;
    margin: 0 0 6px 0;
    color: #ffffff;
    line-height: 1.25;
}
.hero-subtitle {
    font-size: 14px;
    color: #dbeafe;
    margin: 0;
    line-height: 1.5;
}
.stepper-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-bottom: 20px;
}
.step-card {
    border-radius: 12px;
    padding: 14px 16px;
    border: 1.5px solid #e2e8f0;
    background: #f8fafc;
    color: #64748b;
}
.step-card.active {
    background: #eff6ff;
    border-color: #2563eb;
    color: #1e3a8a;
    box-shadow: 0 4px 12px rgba(37, 99, 235, 0.14);
}
.step-card.done {
    background: #ecfdf5;
    border-color: #10b981;
    color: #065f46;
}
.step-tag {
    font-size: 11.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 4px;
}
.step-name {
    font-size: 16px;
    font-weight: 800;
    margin-bottom: 4px;
}
.step-desc {
    font-size: 12.5px;
    opacity: 0.9;
}
.section-box {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-left: 5px solid #1d5b9e;
    border-radius: 12px;
    padding: 16px 20px;
    margin-bottom: 16px;
    color: #0f172a;
}
.gate-card {
    background: #ffffff;
    border: 1.5px solid #cbd5e1;
    border-top: 5px solid #1d5b9e;
    border-radius: 14px;
    padding: 24px 28px;
    max-width: 560px;
    margin: 16px auto;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.06);
}
.cert-card {
    background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
    border: 2px solid #0f766e;
    border-radius: 14px;
    padding: 22px 26px;
    color: #0f172a;
    box-shadow: 0 8px 20px rgba(15, 118, 110, 0.1);
}
.cert-header {
    border-bottom: 2px dashed #cbd5e1;
    padding-bottom: 12px;
    margin-bottom: 14px;
}
.log-badge {
    display: inline-block;
    font-size: 11.5px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: 999px;
    margin-right: 6px;
}
.badge-h { background: #dbeafe; color: #1e40af; }
.badge-g { background: #d1fae5; color: #065f46; }
.badge-clo { background: #fef3c7; color: #92400e; }
@media (max-width: 768px) {
    .stepper-grid { grid-template-columns: repeat(2, 1fr); }
    .hero-svg { display: none; }
}
</style>""",
    unsafe_allow_html=True,
)

# ==========================================
# 2. CẤU HÌNH GEMINI API (ĐA KEY + FALLBACK), SHEETS & MÃ LỚP
# ==========================================
def load_api_keys():
    keys = []
    for k_name in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        val = str(st.secrets.get(k_name, "")).strip()
        if val and val not in keys:
            keys.append(val)
    extra = str(st.secrets.get("GEMINI_API_KEYS", "")).strip()
    if extra:
        for item in extra.split(","):
            v = item.strip()
            if v and v not in keys:
                keys.append(v)
    return keys


API_KEYS = load_api_keys()
if not API_KEYS:
    st.error("Chưa cấu hình API Key. Vui lòng thêm GEMINI_API_KEY vào phần Secrets trên Streamlit Cloud.")
    st.stop()


def load_model_candidates():
    raw = str(st.secrets.get("GEMINI_MODELS", "")).strip()
    if raw:
        parsed = [m.strip() for m in raw.split(",") if m.strip()]
        if parsed:
            return parsed
    # Danh sách mặc định: ưu tiên mô hình chính, tự chuyển sang bản nhẹ hơn nếu quá tải
    return ["gemini-3.8-flash", "gemini-3.8-flash-lite", "gemini-2.5-flash-lite"]


MODEL_CANDIDATES = load_model_candidates()
GSHEET_URL = str(st.secrets.get("GSHEET_WEBHOOK_URL", "")).strip()

RAW_PASSCODES = str(st.secrets.get("CLASS_PASSCODE", "LHU2026")).strip()
VALID_PASSCODES = [code.strip().upper() for code in RAW_PASSCODES.split(",") if code.strip()]


@st.cache_resource
def get_gemini_client(api_key):
    return genai.Client(api_key=api_key)


COURSE_LIST = [
    "Nền Móng",
    "Cơ học Đất",
    "Kết cấu Bê tông Cốt thép",
    "Sức bền Vật liệu",
    "Kết cấu Thép / Khác",
]

CLO_LIST = [
    "CLO1 – Nhận diện & mô hình hóa bài toán",
    "CLO2 – Tính toán & tuân thủ TCVN hiện hành",
    "CLO3 – Ứng dụng phần mềm & kiểm chứng kỹ thuật",
    "CLO4 – Giải trình & bảo vệ phương án kỹ thuật",
]

SYSTEM_INSTRUCTION_N = """
Bạn là người đồng hành học tập kiêm trợ giảng thân thiện ngành Kỹ thuật Xây dựng tại ĐH Lạc Hồng.
Sinh viên đang ở BƯỚC N (NHẬN DIỆN VẤN ĐỀ) trong quy trình N.H.K.G.
YÊU CẦU TRÌNH BÀY NGẮN GỌN, SÚC TÍCH (tối đa ~200–250 từ, gạch đầu dòng rõ ràng để phản hồi nhanh):
1. Nếu có ảnh đề bài, tóm tắt nhanh các thông số đầu vào chính đọc được (nhắc kiểm tra lại nếu ảnh mờ).
2. Chỉ ra 2–3 khái niệm cốt lõi và TCVN liên quan (VD: TCVN 2737:2023, TCVN 10304:2014, TCVN 9362:2012...) gắn với mục tiêu CLO sinh viên đã chọn.
3. Gợi ý 2 câu hỏi ngắn để sinh viên hỏi tiếp ở Bước H.
QUY TẮC TUYỆT ĐỐI: KHÔNG giải hộ bài tập, KHÔNG thế số, KHÔNG đưa đáp số cuối cùng.
"""

SYSTEM_INSTRUCTION_H = """
Bạn là người đồng hành học tập kiêm trợ giảng tận tâm ngành Kỹ thuật Xây dựng tại ĐH Lạc Hồng, hỗ trợ sinh viên ở BƯỚC H (HỎI).
YÊU CẦU: Trả lời thân thiện, đi thẳng trọng tâm, ngắn gọn dễ hiểu (tối đa ~250 từ), bám sát mục tiêu CLO sinh viên đang rèn luyện.
QUY TẮC TỐI THƯỢNG:
1. KHÔNG giải hộ bài tập hay đưa đáp án tính toán cuối cùng.
2. Nêu ngắn gọn trình tự các bước giải, công thức tổng quát, ý nghĩa vật lý và đặt 1 câu hỏi gợi mở ngược lại sinh viên.
3. Cuối câu trả lời, nhắc nhẹ sinh viên sang Bước K để đối chiếu TCVN mới nhất hoặc kiểm tra trên Plaxis/SAP2000/Optum.
"""

SYSTEM_INSTRUCTION_K_REVIEW = """
Bạn là giảng viên ngành Kỹ thuật Xây dựng đang kiểm duyệt nhanh "Nhật ký kiểm chứng Bước K" của sinh viên.
Tiêu chí ĐẠT (chỉ cần sinh viên thể hiện tinh thần tự kiểm chứng thật, không cần quá hoàn hảo):
1. Nội dung có nghĩa, liên quan đến bài toán/môn học ở Bước N (không phải gõ bừa, gõ lặp ký tự hay viết chung chung kiểu "em đã kiểm tra xong và thấy đúng").
2. Có nhắc ít nhất MỘT yếu tố kiểm chứng cụ thể: tên/mục TCVN (hoặc giáo trình), đại lượng/đơn vị kỹ thuật, con số đối chiếu tính tay, hoặc kết quả chạy phần mềm (Plaxis, SAP2000, Optum, ETABS...).

ĐỊNH DẠNG TRẢ LỜI BẮT BUỘC (đúng 2 dòng, không thêm chữ khác):
Dòng 1: chỉ ghi đúng 1 từ là DAT hoặc CHUA_DAT
Dòng 2: nhận xét ngắn gọn, thân thiện (1–2 câu tiếng Việt). Nếu DAT hãy khen điểm kiểm chứng tốt; nếu CHUA_DAT hãy chỉ rõ sinh viên cần bổ sung cụ thể thông tin gì (tên TCVN, đại lượng hoặc kết quả đối chiếu) để đạt yêu cầu.
"""


def vn_now_str():
    vn_tz = timezone(timedelta(hours=7))
    return datetime.now(vn_tz).strftime("%d/%m/%Y %H:%M:%S")


def get_clo_code(clo_label):
    return clo_label.split("–")[0].strip() if "–" in clo_label else clo_label[:4].strip()


def compress_image(uploaded_file, max_side=960, quality=75):
    """Tự động xoay đúng chiều và nén ảnh gọn nhẹ để gửi AI nhanh hơn, tránh tràn RAM."""
    raw_bytes = uploaded_file.getvalue()
    orig_kb = max(1, len(raw_bytes) // 1024)
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)

        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            bg = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out_buf = io.BytesIO()
        img.save(out_buf, format="JPEG", quality=quality, optimize=True)
        compressed = out_buf.getvalue()
        new_kb = max(1, len(compressed) // 1024)
        return compressed, "image/jpeg", orig_kb, new_kb
    except Exception:
        return raw_bytes, uploaded_file.type or "image/jpeg", orig_kb, orig_kb


def _is_retryable_error(err_text):
    upper = err_text.upper()
    return any(code in upper for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED"))


def _is_model_not_found(err_text):
    upper = err_text.upper()
    return "404" in upper or "NOT_FOUND" in upper


def call_gemini_stream(contents, system_instruction, placeholder):
    """Gọi Gemini API dạng streaming với cơ chế tự động chuyển mô hình dự phòng & luân phiên API Key."""
    last_error = None
    skip_models = set()

    for round_idx in range(2):
        for model_name in MODEL_CANDIDATES:
            if model_name in skip_models:
                continue
            for key_idx, api_key in enumerate(API_KEYS):
                try:
                    if round_idx == 0 and model_name == MODEL_CANDIDATES[0] and key_idx == 0:
                        placeholder.info("🤖 Trợ lý N.H.K.G đang kết nối và suy nghĩ... (vui lòng đợi giây lát, không bấm lại nút)")
                    else:
                        placeholder.warning(
                            f"⏳ Máy chủ chính đang bận, tự động chuyển sang kênh dự phòng ({model_name})..."
                        )

                    active_client = get_gemini_client(api_key)
                    stream = active_client.models.generate_content_stream(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            temperature=0.4,
                        ),
                    )
                    full_text = ""
                    for chunk in stream:
                        chunk_text = getattr(chunk, "text", None)
                        if chunk_text:
                            full_text += chunk_text
                            placeholder.markdown(full_text + " ▌")

                    if full_text.strip():
                        placeholder.markdown(full_text)
                        st.session_state.active_model_used = model_name
                        return full_text, None
                    last_error = "AI trả về nội dung trống."
                except Exception as exc:
                    last_error = str(exc)
                    if _is_model_not_found(last_error):
                        skip_models.add(model_name)
                        break  # Bỏ qua ngay mô hình 404, chuyển sang mô hình tiếp theo
                    if _is_retryable_error(last_error):
                        continue  # Thử key tiếp theo hoặc mô hình dự phòng
                    placeholder.empty()
                    return None, last_error

        if round_idx == 0:
            time.sleep(2.0)

    placeholder.empty()
    return None, last_error


def call_gemini_once(contents, system_instruction, temperature=0.1):
    """Gọi nhanh 1 lượt (dùng cho kiểm duyệt Bước K), có tự động chuyển mô hình dự phòng."""
    last_error = None
    skip_models = set()

    for model_name in MODEL_CANDIDATES:
        if model_name in skip_models:
            continue
        for api_key in API_KEYS:
            try:
                active_client = get_gemini_client(api_key)
                resp = active_client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=temperature,
                    ),
                )
                text = (resp.text or "").strip()
                if text:
                    return text, None
            except Exception as exc:
                last_error = str(exc)
                if _is_model_not_found(last_error):
                    skip_models.add(model_name)
                    break
                if _is_retryable_error(last_error):
                    continue
                return None, last_error
    return None, last_error


def review_step_k_note(note_text):
    """Kiểm duyệt ngữ nghĩa Nhật ký Bước K bằng AI; tự động cho qua kèm ghi chú nếu API bận."""
    review_prompt = (
        f"Học phần: {st.session_state.course_name}\n"
        f"Mục tiêu CLO: {st.session_state.clo_target}\n"
        f"Vướng mắc Bước N: {st.session_state.stuck_point}\n"
        f"Nhật ký kiểm chứng Bước K của sinh viên:\n{note_text}\n\n"
        "Hãy đánh giá DAT hoặc CHUA_DAT theo đúng 2 dòng yêu cầu."
    )
    raw, err = call_gemini_once(review_prompt, SYSTEM_INSTRUCTION_K_REVIEW, temperature=0.1)
    if err or not raw:
        return (
            True,
            "Hệ thống kiểm duyệt AI đang tạm bận nên đã ghi nhận tạm nhật ký của bạn để chuyển sang Bước G (giảng viên sẽ xem thêm trên Phiếu Minh Chứng).",
            True,
        )

    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    verdict_line = lines[0].upper() if lines else ""
    feedback = " ".join(lines[1:]).strip() if len(lines) > 1 else ""

    if "CHUA_DAT" in verdict_line:
        if not feedback:
            feedback = "Nhật ký còn hơi chung chung. Hãy ghi rõ tên/mục TCVN bạn đã tra cứu hoặc con số/kết quả đối chiếu cụ thể nhé!"
        return False, feedback, False

    if not feedback:
        feedback = "Bạn đã thực hiện kiểm chứng cụ thể và bám sát bài toán. Rất tốt!"
    return True, feedback, False


@st.cache_data(ttl=30, show_spinner=False)
def fetch_gsheet_logs(webhook_url):
    """Đọc danh sách nhật ký Hỏi - Đáp từ Google Sheets qua Apps Script."""
    if not webhook_url:
        return [], "Chưa cấu hình GSHEET_WEBHOOK_URL trong Secrets."
    try:
        resp = requests.get(webhook_url, timeout=12)
        resp.raise_for_status()
        data = resp.json()
        if data.get("status") == "ok":
            return data.get("records", []), None
        return [], data.get("message", "Không đọc được dữ liệu từ Google Sheets.")
    except Exception as exc:
        return [], f"Không thể kết nối Google Sheets: {exc}"


def _post_gsheet_worker(url, payload):
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception:
        pass


def save_to_gsheet_async(buoc, cau_hoi="", phan_hoi_ai="", kiem_chung="", ket_luan=""):
    """Ghi nhật ký chạy nền về Google Sheets, tự gắn thẻ [CLO] tương thích bảng tính hiện có."""
    if not GSHEET_URL:
        return
    clo_code = get_clo_code(st.session_state.clo_target)
    tagged_issue = f"[{clo_code}] {st.session_state.issue_type}"
    payload = {
        "thoi_gian": vn_now_str(),
        "buoc": buoc,
        "ho_ten": st.session_state.student_name.strip() or "Ẩn danh",
        "mssv": st.session_state.student_id.strip() or "Chua_nhap",
        "hoc_phan": st.session_state.course_name,
        "nhom_kho_khan": tagged_issue,
        "clo": st.session_state.clo_target,
        "cau_hoi": cau_hoi,
        "phan_hoi_ai": phan_hoi_ai,
        "kiem_chung": kiem_chung,
        "ket_luan": ket_luan,
    }
    fetch_gsheet_logs.clear()
    threading.Thread(
        target=_post_gsheet_worker,
        args=(GSHEET_URL, payload),
        daemon=True,
    ).start()


# ==========================================
# 3. QUẢN LÝ TRẠNG THÁI (SESSION STATE)
# ==========================================
DEFAULTS = {
    "passcode_ok": len(VALID_PASSCODES) == 0,
    "main_view": "practice",
    "active_step": 1,
    "unlocked_step": 1,
    "student_name": "",
    "student_id": "",
    "course_name": COURSE_LIST[0],
    "clo_target": CLO_LIST[1],
    "active_model_used": MODEL_CANDIDATES[0],
    "problem_img_fp": None,
    "problem_img_bytes": None,
    "problem_img_mime": None,
    "problem_img_name": None,
    "problem_img_info": "",
    "problem_text": "",
    "issue_type": "Hổng lý thuyết / Chưa biết chọn sơ đồ tính",
    "stuck_point": "",
    "n_ai_analysis": "",
    "messages": [],
    "k_check_tcvn": False,
    "k_check_quant": False,
    "k_check_sim": False,
    "k_note": "",
    "k_ai_feedback": "",
    "k_review_passed": None,
    "k_review_fallback": False,
    "g_img_fp": None,
    "g_img_bytes": None,
    "g_img_mime": None,
    "g_img_name": None,
    "g_img_info": "",
    "g_conclusion": "",
    "g_completed": False,
    "g_timestamp": "",
}

for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


def reset_session():
    keep_keys = ("passcode_ok", "student_name", "student_id", "course_name", "clo_target", "main_view")
    for key, value in DEFAULTS.items():
        if key not in keep_keys:
            st.session_state[key] = value if not isinstance(value, list) else []
    st.session_state.main_view = "practice"
    st.rerun()


# ==========================================
# 4. BANNER ĐỒ HỌA CHUNG
# ==========================================
hero_svg = (
    '<svg class="hero-svg" width="124" height="88" viewBox="0 0 140 100" fill="none" xmlns="http://www.w3.org/2000/svg">'
    '<rect x="6" y="82" width="128" height="10" rx="3" fill="#F59E0B" fill-opacity="0.28" stroke="#FBBF24" stroke-width="1.8"/>'
    '<path d="M18 82L28 92M42 82L52 92M66 82L76 92M90 82L100 92M114 82L124 92" stroke="#FBBF24" stroke-width="1.4"/>'
    '<rect x="28" y="64" width="84" height="18" rx="2" fill="#38BDF8" fill-opacity="0.22" stroke="#7DD3FC" stroke-width="2"/>'
    '<rect x="54" y="20" width="32" height="44" rx="2" fill="#60A5FA" fill-opacity="0.25" stroke="#BAE6FD" stroke-width="2"/>'
    '<path d="M70 4V18M70 18L63 11M70 18L77 11" stroke="#FBBF24" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
    '<circle cx="114" cy="26" r="14" fill="#10B981" fill-opacity="0.22" stroke="#34D399" stroke-width="2"/>'
    '<path d="M108 26L112.5 30.5L120.5 21.5" stroke="#6EE7B7" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
    '</svg>'
)

banner_html = (
    '<div class="hero-banner">'
    '<div>'
    '<div class="hero-badge">Khoa Kỹ thuật Công trình • Trường Đại học Lạc Hồng</div>'
    '<h1 class="hero-title">TRỢ LÝ ẢO N.H.K.G (NGÀNH CNKT XÂY DỰNG) – NGƯỜI BẠN ĐỒNG HÀNH 24/7</h1>'
    '<p class="hero-subtitle">'
    'Không gian tự học 24/7 theo quy trình 4 bước gắn Chuẩn đầu ra (CLO): <b>Nhận diện</b> → <b>Hỏi</b> → <b>Kiểm chứng</b> → <b>Giải quyết</b>.<br>'
    'Kiểm duyệt kiểm chứng TCVN, lưu nhật ký tự động và chia sẻ kho kinh nghiệm học tập cho cả lớp.'
    '</p>'
    '</div>'
    f'{hero_svg}'
    '</div>'
)
st.markdown(banner_html, unsafe_allow_html=True)

# ==========================================
# 5. CỔNG XÁC THỰC MÃ LỚP HỌC (PASSCODE GATE)
# ==========================================
if not st.session_state.passcode_ok:
    st.markdown(
        '<div class="gate-card">'
        '<h3 style="margin-top:0; color:#134074;">🔑 Nhập Mã Lớp Học để bắt đầu</h3>'
        '<p style="color:#475569; font-size:14px; margin-bottom:0;">'
        'Ứng dụng dành riêng cho sinh viên các học phần Khoa Kỹ thuật Công trình. '
        'Hãy nhập mã lớp do giảng viên cung cấp (không phân biệt chữ hoa/thường).'
        '</p>'
        '</div>',
        unsafe_allow_html=True,
    )
    c_g1, c_g2, c_g3 = st.columns([1, 1.6, 1])
    with c_g2:
        with st.form("passcode_form"):
            entered_code = st.text_input("Mã lớp học", type="password", placeholder="Nhập mã lớp tại đây...")
            submitted = st.form_submit_button("🔓 Vào không gian tự học N.H.K.G", type="primary", use_container_width=True)
            if submitted:
                if entered_code.strip().upper() in VALID_PASSCODES:
                    st.session_state.passcode_ok = True
                    st.rerun()
                else:
                    st.error("❌ Mã lớp chưa đúng. Bạn vui lòng kiểm tra lại thông báo trên Canvas LMS hoặc nhóm lớp nhé!")
    st.stop()

# ==========================================
# 6. THANH BÊN TRÁI (THÔNG TIN, CLO & CHUYỂN CHẾ ĐỘ)
# ==========================================
with st.sidebar:
    st.markdown("### 🔀 Chức năng chính")
    c_nav1, c_nav2 = st.columns(2)
    with c_nav1:
        if st.button(
            "🏗️ Quy trình",
            type="primary" if st.session_state.main_view == "practice" else "secondary",
            use_container_width=True,
        ):
            st.session_state.main_view = "practice"
            st.rerun()
    with c_nav2:
        if st.button(
            "📚 Nhật ký",
            type="primary" if st.session_state.main_view == "library" else "secondary",
            use_container_width=True,
        ):
            st.session_state.main_view = "library"
            st.rerun()

    st.divider()
    st.markdown("### 🎓 Thông tin học tập")
    st.session_state.student_name = st.text_input(
        "Họ và tên", value=st.session_state.student_name, placeholder="VD: Nguyễn Văn A"
    )
    st.session_state.student_id = st.text_input(
        "Mã số sinh viên (MSSV)", value=st.session_state.student_id, placeholder="VD: 122000123"
    )
    st.session_state.course_name = st.selectbox(
        "Học phần / Đồ án",
        COURSE_LIST,
        index=COURSE_LIST.index(st.session_state.course_name)
        if st.session_state.course_name in COURSE_LIST
        else 0,
    )
    st.session_state.clo_target = st.selectbox(
        "🎯 Mục tiêu Chuẩn đầu ra (CLO)",
        CLO_LIST,
        index=CLO_LIST.index(st.session_state.clo_target)
        if st.session_state.clo_target in CLO_LIST
        else 1,
    )

    if st.session_state.main_view == "practice":
        st.divider()
        st.markdown("### 🧭 Tiến độ quy trình N.H.K.G")
        progress_val = 1.0 if st.session_state.g_completed else (st.session_state.unlocked_step - 1) / 4
        st.progress(progress_val, text=f"Hoàn thành {int(progress_val * 100)}%")

        step_labels = {
            1: "1. [N] Nhận diện vấn đề",
            2: "2. [H] Hỏi trợ lý AI",
            3: "3. [K] Kiểm chứng TCVN",
            4: "4. [G] Giải quyết & Minh chứng",
        }
        for s_num, s_label in step_labels.items():
            is_locked = s_num > st.session_state.unlocked_step
            prefix = (
                "🔒 "
                if is_locked
                else (
                    "✅ "
                    if (s_num < st.session_state.unlocked_step or (s_num == 4 and st.session_state.g_completed))
                    else "👉 "
                )
            )
            if st.button(
                f"{prefix}{s_label}",
                key=f"nav_btn_{s_num}",
                disabled=is_locked,
                use_container_width=True,
            ):
                st.session_state.active_step = s_num
                st.rerun()

        st.divider()
        if st.button("🔄 Làm bài tập mới (Reset)", use_container_width=True):
            reset_session()

    st.divider()
    st.caption(f"⚙️ Mô hình đang dùng: `{st.session_state.active_model_used}` ({len(API_KEYS)} key)")
    if GSHEET_URL:
        st.caption("🟢 Tự động lưu nhật ký (kèm thẻ CLO) về Google Sheets.")
    else:
        st.caption("🟡 Chưa gắn GSHEET_WEBHOOK_URL trong Secrets.")

# =====================================================================
# CHẾ ĐỘ A: THƯ VIỆN HỎI - ĐÁP CỘNG ĐỒNG & NHẬT KÝ HỌC TẬP CÁ NHÂN
# =====================================================================
if st.session_state.main_view == "library":
    col_h1, col_h2 = st.columns([4, 1])
    with col_h1:
        st.subheader("📚 Kho Nhật ký Hỏi – Đáp & Kinh nghiệm kiểm chứng TCVN")
    with col_h2:
        if st.button("🔄 Tải mới dữ liệu", use_container_width=True):
            fetch_gsheet_logs.clear()
            st.rerun()

    records, err = fetch_gsheet_logs(GSHEET_URL)
    if err:
        st.warning(f"⚠️ {err}")
        st.info("Giảng viên cần dán đường dẫn Web App từ Google Apps Script vào mục `GSHEET_WEBHOOK_URL` trong Streamlit Secrets.")
        st.stop()

    mode = st.radio(
        "Chọn chế độ xem:",
        ["🌐 Thư viện chung của lớp (Ẩn danh để học cùng bạn)", "👤 Nhật ký cá nhân của tôi (Tra cứu theo MSSV)"],
        horizontal=True,
    )

    f1, f2, f3, f4 = st.columns([1.1, 1.0, 1.1, 1.4])
    with f1:
        filter_course = st.selectbox("Học phần", ["Tất cả"] + COURSE_LIST)
    with f2:
        filter_clo = st.selectbox("Chuẩn đầu ra (CLO)", ["Tất cả", "CLO1", "CLO2", "CLO3", "CLO4"])
    with f3:
        filter_type = st.selectbox(
            "Loại bản ghi",
            ["Tất cả", "Đã kiểm chứng TCVN (Bước G)", "Lượt Hỏi – Đáp AI (Bước H)"],
        )
    with f4:
        keyword = st.text_input("Tìm từ khóa", placeholder="VD: móng đơn, TCVN 2737, Plaxis...")

    lookup_mssv = ""
    if mode.startswith("👤"):
        lookup_mssv = st.text_input(
            "Nhập chính xác MSSV của bạn để xem lịch sử cá nhân:",
            value=st.session_state.student_id,
            placeholder="VD: 122000123",
        ).strip()
        if not lookup_mssv:
            st.info("👆 Hãy nhập MSSV của bạn để tra cứu lại các câu hỏi và kết luận đã lưu.")
            st.stop()

    filtered = []
    kw = keyword.strip().lower()
    for rec in records:
        if filter_course != "Tất cả" and rec.get("hoc_phan") != filter_course:
            continue
        if filter_clo != "Tất cả":
            issue_str = (rec.get("nhom_kho_khan") or "") + " " + (rec.get("clo") or "")
            if filter_clo not in issue_str:
                continue
        if filter_type == "Đã kiểm chứng TCVN (Bước G)" and rec.get("buoc") != "Hoan_Thanh_G":
            continue
        if filter_type == "Lượt Hỏi – Đáp AI (Bước H)" and rec.get("buoc") != "Hoi_Dap":
            continue
        if mode.startswith("👤") and rec.get("mssv", "").strip().lower() != lookup_mssv.lower():
            continue
        if kw:
            haystack = " ".join(
                [
                    rec.get("cau_hoi", ""),
                    rec.get("phan_hoi_ai", ""),
                    rec.get("kiem_chung", ""),
                    rec.get("ket_luan", ""),
                    rec.get("nhom_kho_khan", ""),
                ]
            ).lower()
            if kw not in haystack:
                continue
        filtered.append(rec)

    m1, m2, m3 = st.columns(3)
    m1.metric("Tổng bản ghi phù hợp", len(filtered))
    m2.metric("Lượt Hỏi – Đáp AI", sum(1 for r in filtered if r.get("buoc") == "Hoi_Dap"))
    m3.metric("Bài đã kiểm chứng TCVN", sum(1 for r in filtered if r.get("buoc") == "Hoan_Thanh_G"))

    st.divider()
    if not filtered:
        st.info("Chưa có dữ liệu nhật ký nào khớp với bộ lọc hiện tại.")
    else:
        for idx, rec in enumerate(filtered):
            is_g = rec.get("buoc") == "Hoan_Thanh_G"
            tag_label = "✅ ĐÃ KIỂM CHỨNG TCVN (Bước G)" if is_g else "💬 HỎI – ĐÁP AI (Bước H)"
            short_q = (rec.get("cau_hoi") or "(Không có tiêu đề)").strip().replace("\n", " ")
            if len(short_q) > 90:
                short_q = short_q[:90] + "..."

            header_title = f"{tag_label} | {rec.get('hoc_phan', '')} — {short_q} ({rec.get('thoi_gian', '')})"
            with st.expander(header_title, expanded=(idx < 2)):
                badge_cls = "badge-g" if is_g else "badge-h"
                owner_info = (
                    f" • 👤 {html.escape(rec.get('ho_ten', ''))} ({html.escape(rec.get('mssv', ''))})"
                    if mode.startswith("👤")
                    else " • 👥 Chia sẻ ẩn danh"
                )
                st.markdown(
                    f'<span class="log-badge {badge_cls}">{tag_label}</span>'
                    f'<span style="font-size:13px; color:#475569;">'
                    f'Phân loại: <b>{html.escape(rec.get("nhom_kho_khan", ""))}</b>{owner_info}</span>',
                    unsafe_allow_html=True,
                )

                if is_g:
                    st.markdown(f"**🎯 Điểm vướng mắc ban đầu [N]:** {rec.get('cau_hoi', '')}")
                    st.success(f"**🛡️ Nhật ký kiểm chứng TCVN & Mô phỏng [K]:**\n\n{rec.get('kiem_chung', '')}")
                    st.info(f"**✍️ Kết luận chuẩn hóa (1 Dòng) [G]:**\n\n{rec.get('ket_luan', '')}")
                else:
                    st.markdown(f"**❓ Câu hỏi của sinh viên:**\n\n{rec.get('cau_hoi', '')}")
                    st.markdown("**🤖 Gợi ý từ người đồng hành N.H.K.G:**")
                    st.markdown(rec.get("phan_hoi_ai", ""))
    st.stop()

# =====================================================================
# CHẾ ĐỘ B: THỰC HÀNH QUY TRÌNH 4 BƯỚC N.H.K.G
# =====================================================================
steps_meta = [
    (1, "Bước N", "Nhận diện", "Tải ảnh đề & khoanh vùng chỗ bí"),
    (2, "Bước H", "Hỏi (Prompt)", "Hỏi phương pháp, không xin đáp án"),
    (3, "Bước K", "Kiểm chứng", "3 màng lọc & AI kiểm duyệt TCVN"),
    (4, "Bước G", "Giải quyết", "Nộp minh chứng 1 Ảnh – 1 Dòng"),
]

stepper_html = '<div class="stepper-grid">'
for s_num, s_code, s_title, s_desc in steps_meta:
    if s_num < st.session_state.unlocked_step or (s_num == 4 and st.session_state.g_completed):
        cls, badge = "done", "✅ Đã hoàn thành"
    elif s_num == st.session_state.active_step:
        cls, badge = "active", "🔵 Đang thực hiện"
    elif s_num <= st.session_state.unlocked_step:
        cls, badge = "", "🔓 Đã mở khóa"
    else:
        cls, badge = "", "🔒 Đang khóa"

    stepper_html += (
        f'<div class="step-card {cls}">'
        f'<div class="step-tag">{s_code} • {badge}</div>'
        f'<div class="step-name">{s_title}</div>'
        f'<div class="step-desc">{s_desc}</div>'
        f'</div>'
    )
stepper_html += '</div>'
st.markdown(stepper_html, unsafe_allow_html=True)

# ------------------------------------------
# BƯỚC 1: [N] NHẬN DIỆN VẤN ĐỀ
# ------------------------------------------
if st.session_state.active_step == 1:
    st.markdown(
        '<div class="section-box">'
        f'<b>🎯 Bước N – Nhận diện đúng vấn đề ({html.escape(get_clo_code(st.session_state.clo_target))}):</b> '
        'Chụp ảnh đề bài/sơ đồ tính (ảnh tự động nén gọn) và ghi ngắn gọn điểm bạn đang vướng. '
        'Bấm nút <b>1 lần duy nhất</b> và đợi vài giây để AI phân tích.'
        '</div>',
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns([1, 1.15], gap="large")

    with col_left:
        st.subheader("📷 1. Tải ảnh đề bài / sơ đồ tính")
        uploaded_problem = st.file_uploader(
            "Chọn ảnh chụp đề bài (PNG, JPG, JPEG)",
            type=["png", "jpg", "jpeg"],
            key="uploader_step_n",
        )
        if uploaded_problem is not None:
            fp = (uploaded_problem.name, uploaded_problem.size)
            if fp != st.session_state.problem_img_fp:
                comp_bytes, comp_mime, orig_kb, new_kb = compress_image(uploaded_problem)
                st.session_state.problem_img_fp = fp
                st.session_state.problem_img_bytes = comp_bytes
                st.session_state.problem_img_mime = comp_mime
                st.session_state.problem_img_name = uploaded_problem.name
                st.session_state.problem_img_info = f"Đã tối ưu: {orig_kb} KB → {new_kb} KB"

        if st.session_state.problem_img_bytes:
            st.image(
                st.session_state.problem_img_bytes,
                caption=f"{st.session_state.problem_img_name} ({st.session_state.problem_img_info})",
                width=420,
            )
            if st.button("🗑️ Xóa ảnh đề bài này"):
                st.session_state.problem_img_fp = None
                st.session_state.problem_img_bytes = None
                st.session_state.problem_img_mime = None
                st.session_state.problem_img_name = None
                st.session_state.problem_img_info = ""
                st.rerun()
        else:
            st.info("Mẹo: Chụp thẳng góc, rõ số liệu địa chất, tải trọng chân cột hoặc mặt cắt móng để AI đọc nhanh và chính xác.")

    with col_right:
        st.subheader("🧭 2. Tự khoanh vùng điểm vướng mắc")
        issue_options = [
            "Hổng lý thuyết / Chưa biết chọn sơ đồ tính",
            "Chưa rõ công thức / Hệ số theo TCVN",
            "Bị kẹt ở bước tính toán trung gian",
            "Lỗi mô hình hóa trên Plaxis / SAP2000 / Optum",
        ]
        with st.form("step_n_form"):
            problem_text_in = st.text_area(
                "Nội dung đề bài bổ sung (tùy chọn nếu đã tải ảnh, bắt buộc nếu không tải ảnh)",
                value=st.session_state.problem_text,
                height=90,
                placeholder="VD: Móng đơn kích thước 2.4x2.8m đặt trên nền đất sét pha, tải trọng N = 1200 kN...",
            )
            issue_type_in = st.selectbox(
                "Bạn đang gặp nhóm khó khăn nào?",
                issue_options,
                index=issue_options.index(st.session_state.issue_type)
                if st.session_state.issue_type in issue_options
                else 0,
            )
            stuck_point_in = st.text_area(
                "Mô tả cụ thể chỗ bạn đang bí (Bắt buộc ≥ 15 ký tự) *",
                value=st.session_state.stuck_point,
                height=110,
                placeholder="VD: Em chưa biết cách xác định chiều sâu vùng chịu nén Za khi tính lún theo phương pháp cộng lún từng lớp...",
            )
            submit_n = st.form_submit_button(
                "🔍 Phân tích đề bài & Xác nhận Bước N",
                type="primary",
                use_container_width=True,
            )

    n_stream_placeholder = st.empty()

    if submit_n:
        st.session_state.problem_text = problem_text_in
        st.session_state.issue_type = issue_type_in
        st.session_state.stuck_point = stuck_point_in

        has_problem = bool(st.session_state.problem_img_bytes or st.session_state.problem_text.strip())
        if not has_problem:
            st.warning("⚠️ Bạn cần tải lên ít nhất 1 ảnh đề bài hoặc nhập nội dung đề bài.")
        elif len(st.session_state.stuck_point.strip()) < 15:
            st.warning("⚠️ Bạn hãy mô tả cụ thể hơn chỗ mình đang bí (ít nhất 15 ký tự).")
        else:
            n_prompt = (
                f"Học phần: {st.session_state.course_name}\n"
                f"Mục tiêu Chuẩn đầu ra: {st.session_state.clo_target}\n"
                f"Nhóm khó khăn: {st.session_state.issue_type}\n"
                f"Nội dung đề bổ sung: {st.session_state.problem_text or 'Xem trong ảnh đính kèm'}\n"
                f"Điểm sinh viên đang bí: {st.session_state.stuck_point}\n"
                "Hãy phân tích Bước N (Nhận diện) ngắn gọn theo đúng vai trò người đồng hành."
            )
            parts = [n_prompt]
            if st.session_state.problem_img_bytes:
                parts.append(
                    types.Part.from_bytes(
                        data=st.session_state.problem_img_bytes,
                        mime_type=st.session_state.problem_img_mime or "image/jpeg",
                    )
                )

            reply, err = call_gemini_stream(parts, SYSTEM_INSTRUCTION_N, n_stream_placeholder)
            if reply:
                st.session_state.n_ai_analysis = reply
                st.session_state.unlocked_step = max(st.session_state.unlocked_step, 2)
                st.rerun()
            elif err and _is_retryable_error(err):
                st.warning("⏳ Tất cả kênh AI đang cao điểm tạm thời. Bạn đợi 10–15 giây rồi bấm lại 1 lần nhé!")
            else:
                st.error(f"Lỗi kết nối AI: {err}")

    if st.session_state.n_ai_analysis:
        st.success("✅ Đã hoàn thành Bước N! Dưới đây là bản đồ kiến thức cần tập trung:")
        st.markdown(st.session_state.n_ai_analysis)
        if st.button("➡️ Tiếp tục sang Bước H (Trao đổi cùng Trợ lý AI)", type="primary", use_container_width=True):
            st.session_state.active_step = 2
            st.rerun()

# ------------------------------------------
# BƯỚC 2: [H] HỎI (STREAMING + LƯU LOG NỀN)
# ------------------------------------------
elif st.session_state.active_step == 2:
    st.markdown(
        '<div class="section-box">'
        f'<b>💬 Bước H – Hỏi cách làm ({html.escape(get_clo_code(st.session_state.clo_target))}):</b> '
        'Đặt câu hỏi về trình tự giải, công thức hoặc cách tra bảng. '
        'Câu trả lời sẽ hiện trực tiếp từng dòng và tự động lưu vào <b>Nhật ký học tập</b>.'
        '</div>',
        unsafe_allow_html=True,
    )

    with st.expander("📌 Xem lại đề bài & Nhận diện từ Bước N", expanded=False):
        c1, c2 = st.columns([1, 1.5])
        with c1:
            if st.session_state.problem_img_bytes:
                st.image(st.session_state.problem_img_bytes, width=320)
            if st.session_state.problem_text:
                st.write("**Đề bài:**", st.session_state.problem_text)
        with c2:
            st.write("**Mục tiêu CLO:**", st.session_state.clo_target)
            st.write("**Điểm vướng mắc:**", st.session_state.stuck_point)
            st.markdown(st.session_state.n_ai_analysis)

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    user_turns = sum(1 for m in st.session_state.messages if m["role"] == "user")
    if user_turns >= 1:
        st.success(f"Bạn đã trao đổi {user_turns} lượt với Trợ lý AI. Khi đã rõ hướng giải, hãy sang Bước K để kiểm chứng nhé!")
        if st.button("🛡️ Đã nắm phương pháp → Chuyển sang Bước K (Kiểm chứng)", type="primary", use_container_width=True):
            st.session_state.unlocked_step = max(st.session_state.unlocked_step, 3)
            st.session_state.active_step = 3
            st.rerun()
    else:
        st.info("🔒 Hãy đặt ít nhất 1 câu hỏi về phương pháp giải bên dưới để mở khóa Bước K.")

    attach_img_h = False
    if st.session_state.problem_img_bytes:
        attach_img_h = st.checkbox(
            "📷 Gửi kèm lại ảnh đề bài trong lượt hỏi này (mặc định tắt để phản hồi nhanh hơn; chỉ bật khi cần AI soi lại hình vẽ)",
            value=False,
        )

    prompt = st.chat_input("Nhập câu hỏi về phương pháp (VD: Giải thích cách chia lớp phân tố khi tính lún?)")
    if prompt:
        st.chat_message("user").markdown(prompt)
        st.session_state.messages.append({"role": "user", "content": prompt})

        recent_history = "\n".join(
            f"{'Sinh viên' if m['role'] == 'user' else 'Trợ lý'}: {m['content']}"
            for m in st.session_state.messages[-6:]
        )
        n_summary = (st.session_state.n_ai_analysis or "")[:1200]
        full_prompt = (
            f"Bối cảnh Bước N ({st.session_state.course_name} | {st.session_state.clo_target}):\n"
            f"- Đề bài: {st.session_state.problem_text or 'Đã phân tích từ ảnh ở Bước N'}\n"
            f"- Điểm bí: {st.session_state.stuck_point}\n"
            f"- Tóm tắt Bước N: {n_summary}\n\n"
            f"Lịch sử trao đổi gần đây:\n{recent_history}\n\n"
            "Hãy trả lời ngắn gọn câu hỏi mới nhất của sinh viên theo đúng quy tắc Bước H (gợi ý phương pháp, không giải hộ)."
        )
        parts = [full_prompt]
        if attach_img_h and st.session_state.problem_img_bytes:
            parts.append(
                types.Part.from_bytes(
                    data=st.session_state.problem_img_bytes,
                    mime_type=st.session_state.problem_img_mime or "image/jpeg",
                )
            )

        with st.chat_message("assistant"):
            reply_placeholder = st.empty()
            reply, err = call_gemini_stream(parts, SYSTEM_INSTRUCTION_H, reply_placeholder)

        if reply:
            st.session_state.messages.append({"role": "assistant", "content": reply})
            save_to_gsheet_async(buoc="Hoi_Dap", cau_hoi=prompt, phan_hoi_ai=reply)
            st.rerun()
        elif err and _is_retryable_error(err):
            st.warning("⏳ Tất cả kênh AI đang cao điểm tạm thời. Bạn đợi 10–15 giây rồi gửi lại câu hỏi nhé!")
        else:
            st.error(f"Lỗi kết nối AI: {err}")

# ------------------------------------------
# BƯỚC 3: [K] KIỂM CHỨNG QUA 3 MÀNG LỌC + AI KIỂM DUYỆT NGỮ NGHĨA
# ------------------------------------------
elif st.session_state.active_step == 3:
    st.markdown(
        '<div class="section-box">'
        '<b>🛡️ Bước K – Màng lọc của người kỹ sư (Có AI kiểm duyệt nội dung):</b> '
        'Hãy rà soát đủ <b>3 màng lọc</b> và ghi rõ <i>tên/mục TCVN đã tra cứu, giá trị đối chiếu hoặc kết quả phần mềm</i>. '
        'Hệ thống sẽ kiểm duyệt nhanh nhật ký kiểm chứng trước khi mở khóa Bước G.'
        '</div>',
        unsafe_allow_html=True,
    )

    with st.form("step_k_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown("#### ⚖️ 1. Màng lọc Pháp lý")
            k_tcvn_in = st.checkbox(
                "Em đã đối chiếu công thức và hệ số với TCVN mới nhất (VD: TCVN 2737:2023, TCVN 10304:2014, TCVN 9362:2012).",
                value=st.session_state.k_check_tcvn,
            )
        with c2:
            st.markdown("#### 📐 2. Màng lọc Định lượng")
            k_quant_in = st.checkbox(
                "Em đã kiểm tra thứ nguyên (kN, m, kPa), bậc độ lớn và tính hợp lý vật lý của kết quả tính toán.",
                value=st.session_state.k_check_quant,
            )
        with c3:
            st.markdown("#### 💻 3. Màng lọc Mô phỏng")
            k_sim_in = st.checkbox(
                "Em đã kiểm chứng lại bằng tính tay độc lập hoặc chạy mô hình kiểm tra trên Plaxis / SAP2000 / Optum.",
                value=st.session_state.k_check_sim,
            )

        st.divider()
        k_note_in = st.text_area(
            "📝 Nhật ký kiểm chứng (Bắt buộc ≥ 20 ký tự & nêu dẫn chứng cụ thể) *",
            value=st.session_state.k_note,
            height=120,
            placeholder="VD: AI gợi ý hệ số tin cậy tải trọng theo TCVN 2737:1995 là 1.2, em đã tra lại Bảng 4 TCVN 2737:2023 và chỉnh lại; kiểm tra độ lún trên Plaxis ra 2.4 cm < [S] = 8 cm.",
        )

        submit_k = st.form_submit_button(
            "🔎 Kiểm duyệt Nhật ký Bước K → Mở khóa Bước G",
            type="primary",
            use_container_width=True,
        )

    if submit_k:
        st.session_state.k_check_tcvn = k_tcvn_in
        st.session_state.k_check_quant = k_quant_in
        st.session_state.k_check_sim = k_sim_in
        st.session_state.k_note = k_note_in

        if not (k_tcvn_in and k_quant_in and k_sim_in):
            st.warning("⚠️ Bạn phải thực hiện và tích đủ cả 3 màng lọc (Pháp lý – Định lượng – Mô phỏng).")
        elif len(k_note_in.strip()) < 20:
            st.warning("⚠️ Hãy ghi chi tiết hơn nội dung bạn đã đối chiếu với TCVN hoặc phần mềm (ít nhất 20 ký tự).")
        else:
            with st.spinner("🔎 Trợ lý N.H.K.G đang kiểm duyệt tính cụ thể của Nhật ký kiểm chứng..."):
                passed, feedback, is_fallback = review_step_k_note(k_note_in.strip())

            st.session_state.k_review_passed = passed
            st.session_state.k_ai_feedback = feedback
            st.session_state.k_review_fallback = is_fallback

            if passed:
                st.session_state.unlocked_step = 4
                st.session_state.active_step = 4
                st.rerun()

    if st.session_state.k_review_passed is False and st.session_state.k_ai_feedback:
        st.warning(f"📌 **Nhật ký Bước K chưa đủ thông tin kiểm chứng:** {st.session_state.k_ai_feedback}")
    elif st.session_state.k_review_passed is True and st.session_state.k_ai_feedback:
        st.success(f"✅ **Nhận xét kiểm duyệt Bước K:** {st.session_state.k_ai_feedback}")
        if st.button("➡️ Sang Bước G (Giải quyết & Xuất Phiếu Minh Chứng)", type="primary", use_container_width=True):
            st.session_state.active_step = 4
            st.rerun()

# ------------------------------------------
# BƯỚC 4: [G] GIẢI QUYẾT & LƯU NỀN VỀ SHEETS
# ------------------------------------------
elif st.session_state.active_step == 4:
    if st.session_state.k_ai_feedback:
        if st.session_state.k_review_fallback:
            st.info(f"ℹ️ {st.session_state.k_ai_feedback}")
        else:
            st.success(f"✅ **Kiểm duyệt Bước K đạt yêu cầu:** {st.session_state.k_ai_feedback}")

    st.markdown(
        '<div class="section-box">'
        '<b>🎓 Bước G – Luật "1 Ảnh – 1 Dòng":</b> Tải lên <b>1 ảnh minh chứng</b> (khoảnh khắc bắt lỗi AI, bài giải tay đã chuẩn hóa '
        'hoặc kết quả Plaxis/SAP2000) kèm <b>1 dòng kết luận</b> theo TCVN để xuất <b>Phiếu Minh Chứng</b> nộp lên Canvas LMS.'
        '</div>',
        unsafe_allow_html=True,
    )

    col_g1, col_g2 = st.columns([1, 1.2], gap="large")
    with col_g1:
        st.subheader("🖼️ 1 Ảnh minh chứng")
        evidence_file = st.file_uploader(
            "Tải ảnh chụp màn hình minh chứng (PNG, JPG, JPEG)",
            type=["png", "jpg", "jpeg"],
            key="uploader_step_g",
        )
        if evidence_file is not None:
            fp_g = (evidence_file.name, evidence_file.size)
            if fp_g != st.session_state.g_img_fp:
                comp_bytes, comp_mime, orig_kb, new_kb = compress_image(evidence_file)
                st.session_state.g_img_fp = fp_g
                st.session_state.g_img_bytes = comp_bytes
                st.session_state.g_img_mime = comp_mime
                st.session_state.g_img_name = evidence_file.name
                st.session_state.g_img_info = f"Đã tối ưu: {orig_kb} KB → {new_kb} KB"

        if st.session_state.g_img_bytes:
            st.image(
                st.session_state.g_img_bytes,
                caption=f"{st.session_state.g_img_name} ({st.session_state.g_img_info})",
                width=420,
            )

    with col_g2:
        st.subheader("✍️ 1 Dòng kết luận chuẩn hóa")
        with st.form("step_g_form"):
            g_conclusion_in = st.text_area(
                "Ghi ngắn gọn giải pháp cuối cùng sau khi đã kiểm chứng (≥ 15 ký tự) *",
                value=st.session_state.g_conclusion,
                height=130,
                placeholder="VD: Đã chỉnh lại hệ số độ tin cậy theo TCVN 2737:2023 và kiểm tra độ lún móng đơn S = 2.4 cm đạt điều kiện theo TCVN 9362:2012.",
            )
            submit_g = st.form_submit_button(
                "🏆 Hoàn tất quy trình & Xuất Phiếu Minh Chứng",
                type="primary",
                use_container_width=True,
            )

        if submit_g:
            st.session_state.g_conclusion = g_conclusion_in
            if not st.session_state.g_img_bytes:
                st.warning("⚠️ Bạn cần tải lên 1 ảnh minh chứng theo quy tắc '1 Ảnh – 1 Dòng'.")
            elif len(g_conclusion_in.strip()) < 15:
                st.warning("⚠️ Hãy viết rõ 1 dòng kết luận chuẩn hóa (ít nhất 15 ký tự).")
            else:
                st.session_state.g_timestamp = vn_now_str()
                st.session_state.g_completed = True
                save_to_gsheet_async(
                    buoc="Hoan_Thanh_G",
                    cau_hoi=st.session_state.stuck_point,
                    phan_hoi_ai=f"Hoàn tất sau {sum(1 for m in st.session_state.messages if m['role'] == 'user')} lượt hỏi AI ({get_clo_code(st.session_state.clo_target)})",
                    kiem_chung=st.session_state.k_note,
                    ket_luan=st.session_state.g_conclusion,
                )
                st.rerun()

    if st.session_state.g_completed:
        st.divider()
        st.balloons()

        s_name = st.session_state.student_name.strip() or "(Chưa nhập họ tên ở thanh bên trái)"
        s_id = st.session_state.student_id.strip() or "Chua_nhap_MSSV"
        q_count = sum(1 for m in st.session_state.messages if m["role"] == "user")

        cert_html = (
            '<div class="cert-card">'
            '<div class="cert-header">'
            '<h3 style="margin:0; color:#0f766e;">🏅 PHIẾU MINH CHỨNG TỰ HỌC QUY TRÌNH N.H.K.G</h3>'
            f'<div style="font-size:13px; color:#475569; margin-top:4px;">Khoa Kỹ thuật Công trình – Trường Đại học Lạc Hồng | Thời gian hoàn tất: <b>{st.session_state.g_timestamp}</b></div>'
            '</div>'
            f'<p><b>Sinh viên:</b> {html.escape(s_name)} &nbsp;|&nbsp; <b>MSSV:</b> {html.escape(s_id)} &nbsp;|&nbsp; <b>Học phần:</b> {html.escape(st.session_state.course_name)}</p>'
            f'<p><b>Mục tiêu Chuẩn đầu ra:</b> <span class="log-badge badge-clo">{html.escape(st.session_state.clo_target)}</span></p>'
            f'<p><b>[N] Điểm nhận diện vướng mắc:</b> {html.escape(st.session_state.stuck_point)}</p>'
            f'<p><b>[H] Số lượt đặt câu hỏi phương pháp với AI:</b> {q_count} lượt</p>'
            f'<p><b>[K] Nhật ký kiểm chứng TCVN &amp; Mô phỏng:</b> {html.escape(st.session_state.k_note)}</p>'
            f'<p><b>[G] Kết luận chuẩn hóa (1 Dòng):</b> {html.escape(st.session_state.g_conclusion)}</p>'
            '</div>'
        )
        st.markdown(cert_html, unsafe_allow_html=True)

        img_b64 = base64.b64encode(st.session_state.g_img_bytes).decode("utf-8")
        img_mime = st.session_state.g_img_mime or "image/jpeg"
        report_html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>Phieu Minh Chung NHKG - {html.escape(s_id)}</title>
<style>
  body {{ font-family: Arial, sans-serif; max-width: 820px; margin: 28px auto; color: #0f172a; line-height: 1.6; }}
  .box {{ border: 2px solid #0f766e; border-radius: 12px; padding: 24px 28px; }}
  h2 {{ color: #0f766e; margin-top: 0; }}
  .meta {{ color: #475569; font-size: 14px; border-bottom: 1px dashed #cbd5e1; padding-bottom: 10px; margin-bottom: 14px; }}
  .clo {{ display: inline-block; background: #fef3c7; color: #92400e; padding: 2px 10px; border-radius: 999px; font-weight: bold; font-size: 13px; }}
  img {{ max-width: 100%; border: 1px solid #cbd5e1; border-radius: 8px; margin-top: 10px; }}
</style>
</head>
<body>
  <div class="box">
    <h2>PHIẾU MINH CHỨNG TỰ HỌC QUY TRÌNH N.H.K.G</h2>
    <div class="meta">Khoa Kỹ thuật Công trình – Trường Đại học Lạc Hồng | Hoàn tất lúc: {st.session_state.g_timestamp}</div>
    <p><b>Sinh viên:</b> {html.escape(s_name)} &nbsp;|&nbsp; <b>MSSV:</b> {html.escape(s_id)} &nbsp;|&nbsp; <b>Học phần:</b> {html.escape(st.session_state.course_name)}</p>
    <p><b>Chuẩn đầu ra (CLO):</b> <span class="clo">{html.escape(st.session_state.clo_target)}</span></p>
    <p><b>1. [N] Nhận diện vấn đề:</b> {html.escape(st.session_state.stuck_point)}</p>
    <p><b>2. [H] Quá trình hỏi AI:</b> Đã thực hiện {q_count} lượt trao đổi định hướng phương pháp.</p>
    <p><b>3. [K] Kiểm chứng TCVN & Mô phỏng:</b> {html.escape(st.session_state.k_note)}</p>
    <p><b>4. [G] Kết luận chuẩn hóa (1 Dòng):</b> {html.escape(st.session_state.g_conclusion)}</p>
    <p><b>Ảnh minh chứng đính kèm (1 Ảnh):</b></p>
    <img src="data:{img_mime};base64,{img_b64}" alt="Anh minh chung NHKG" />
  </div>
</body>
</html>"""

        st.download_button(
            label="📥 Tải Phiếu Minh Chứng (.html) để nộp lên Canvas LMS",
            data=report_html.encode("utf-8"),
            file_name=f"Phieu_NHKG_{get_clo_code(st.session_state.clo_target)}_{s_id}.html",
            mime="text/html",
            use_container_width=True,
        )