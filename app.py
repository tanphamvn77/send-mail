import time
import smtplib
import pandas as pd
import streamlit as st
from email.message import EmailMessage
from email.utils import make_msgid

st.set_page_config(
    page_title="Tool Gửi Mail QR Hàng Loạt",
    # page_icon="📧",  # Hoặc dùng ":material/mail:" cho icon dạng nét mảnh
    page_icon=":material/mail:",
    layout="wide"
)
st.title("Tool Gửi Email Kèm Mã QR Khách Hàng (SMTP)")

# --- SIDEBAR: CẤU HÌNH TÀI KHOẢN GỬI MAIL ---
with st.sidebar:
    st.header("Cấu hình Email gửi")
    provider = st.selectbox(
        "Nhà cung cấp Email",
        ["Microsoft 365 / Outlook", "Gmail", "Tùy chỉnh (Mail Server riêng)"]
    )
    if provider == "Microsoft 365 / Outlook":
        default_host, default_port = "smtp.office365.com", 587
    elif provider == "Gmail":
        default_host, default_port = "smtp.gmail.com", 587
    else:
        default_host, default_port = "", 587

    smtp_host = st.text_input("SMTP Server", value=default_host)
    smtp_port = st.number_input("Cổng (Port)", value=default_port, step=1)
    sender_email = st.text_input("Email người gửi")
    sender_pass = st.text_input("Mật khẩu / App Password", type="password")
    cc_email = st.text_input("CC mặc định (tùy chọn, cách nhau bằng dấu ,)")
    delay_sec = st.number_input("Nghỉ giữa mỗi mail (giây)", min_value=0.5, max_value=10.0, value=1.5, step=0.5)

# --- 1. TẢI DỮ LIỆU ---
col1, col2 = st.columns(2)
with col1:
    excel_file = st.file_uploader("1. Tải lên file Excel danh sách khách hàng (.xlsx)", type=["xlsx", "xls"])
with col2:
    qr_uploads = st.file_uploader(
        "2. Chọn toàn bộ ảnh QR (.png) đã tải từ Fast",
        type=["png"],
        accept_multiple_files=True
    )

def send_one_email(server, sender, to_addr, cc_addr, subject, html_body, qr_bytes):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_addr
    if cc_addr:
        msg["Cc"] = cc_addr
    msg.set_content("Vui lòng xem mã QR thanh toán trong nội dung HTML của email.")

    qr_cid = make_msgid(domain="qr.local")
    final_html = html_body.replace(
        "{QR_IMAGE}",
        f'<img src="cid:{qr_cid[1:-1]}" alt="QR Thanh Toan" style="max-width: 320px; border: 1px solid #ddd;" />'
    )
    msg.add_alternative(
        f'<div style="font-family: Arial, sans-serif; font-size: 14px; line-height: 1.6;">{final_html}</div>',
        subtype="html"
    )
    msg.get_payload()[1].add_related(qr_bytes, maintype="image", subtype="png", cid=qr_cid)
    server.send_message(msg)

if excel_file:
    df_raw = pd.read_excel(excel_file, dtype=str).fillna("")
    cols = df_raw.columns.tolist()

    st.subheader("3. Ánh xạ cột dữ liệu từ Excel")
    c1, c2, c3 = st.columns(3)
    col_ma = c1.selectbox("Cột Mã khách / MST", cols, index=0)
    col_ten = c2.selectbox("Cột Tên khách hàng", cols, index=1 if len(cols) > 1 else 0)
    col_email = c3.selectbox("Cột Email nhận", cols, index=2 if len(cols) > 2 else 0)

    qr_map = {f.name: f for f in qr_uploads}

    def match_qr(ma_khach):
        ma = str(ma_khach).strip()
        if not ma:
            return None
        for fname in qr_map.keys():
            if fname.startswith(ma + "_") or fname == f"{ma}.png":
                return fname
        return None

    records = []
    for _, row in df_raw.iterrows():
        ma = str(row[col_ma]).strip()
        ten = str(row[col_ten]).strip()
        email = str(row[col_email]).strip().replace(";", ",")
        qr_name = match_qr(ma)

        if not email:
            status = "Thiếu Email"
        elif not qr_name:
            status = "Thiếu ảnh QR"
        else:
            status = "Sẵn sàng"

        records.append({
            "MaKhach": ma,
            "TenKhach": ten,
            "Email": email,
            "FileQR": qr_name or "",
            "TrangThai": status
        })

    df_check = pd.DataFrame(records)
    ready_df = df_check[df_check["TrangThai"] == "Sẵn sàng"]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Tổng khách hàng", len(df_check))
    m2.metric("Sẵn sàng gửi", len(ready_df))
    m3.metric("Thiếu ảnh QR", len(df_check[df_check["TrangThai"] == "Thiếu ảnh QR"]))
    m4.metric("Thiếu Email", len(df_check[df_check["TrangThai"] == "Thiếu Email"]))

    st.dataframe(df_check, use_container_width=True, height=250)

    # --- 2. SOẠN NỘI DUNG ---
    st.subheader("4. Nội dung Email")
    subject_tpl = st.text_input(
        "Tiêu đề Email (hỗ trợ {TenKhach}, {MaKhach})",
        value="Thông báo mã QR thanh toán cước CSHT - {TenKhach}"
    )
    body_tpl = st.text_area(
        "Nội dung Email (HTML cơ bản, ảnh QR sẽ tự chèn vào vị trí {QR_IMAGE})",
        height=180,
        value=(
            "<p>Kính gửi <b>{TenKhach}</b> (Mã KH: {MaKhach}),</p>\n"
            "<p>Chúng tôi xin gửi Quý khách mã QR định danh BIDV để thuận tiện thanh toán cước CSHT:</p>\n"
            "<p>{QR_IMAGE}</p>\n"
            "<p>Trân trọng cảm ơn.</p>"
        )
    )

    # --- 3. GỬI THỬ & GỬI HÀNG LOẠT ---
    st.subheader("5. Kiểm tra và Gửi")
    test_col1, test_col2 = st.columns([2, 1], vertical_alignment="bottom")
    test_email = test_col1.text_input("Email nhận thư thử nghiệm (lấy mẫu từ khách hàng đầu tiên)")
    btn_test = test_col2.button("Gửi thử 1 email", disabled=(len(ready_df) == 0), width="stretch")

    if btn_test:
        if not (smtp_host and sender_email and sender_pass and test_email):
            st.error("Vui lòng nhập đủ thông tin SMTP ở cột bên trái và Email nhận thử nghiệm.")
        else:
            sample = ready_df.iloc[0]
            try:
                with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
                    server.starttls()
                    server.login(sender_email, sender_pass)
                    send_one_email(
                        server, sender_email, test_email.strip(), "",
                        subject_tpl.format(TenKhach=sample["TenKhach"], MaKhach=sample["MaKhach"]),
                        body_tpl.format(TenKhach=sample["TenKhach"], MaKhach=sample["MaKhach"], QR_IMAGE="{QR_IMAGE}"),
                        qr_map[sample["FileQR"]].getvalue()
                    )
                st.success(f"Đã gửi thử thành công tới {test_email}!")
            except Exception as e:
                st.error(f"Lỗi khi gửi thử: {e}")

    if st.button("Bắt đầu gửi hàng loạt", type="primary", disabled=(len(ready_df) == 0)):
        if not (smtp_host and sender_email and sender_pass):
            st.error("Vui lòng nhập đầy đủ SMTP Server, Email và Mật khẩu ở cột bên trái.")
        else:
            progress_bar = st.progress(0)
            status_text = st.empty()
            logs = []
            total = len(ready_df)

            try:
                with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
                    server.starttls()
                    server.login(sender_email, sender_pass)

                    for idx, (_, item) in enumerate(ready_df.iterrows(), start=1):
                        ma, ten, email, qr_fname = item["MaKhach"], item["TenKhach"], item["Email"], item["FileQR"]
                        try:
                            send_one_email(
                                server, sender_email, email, cc_email.strip(),
                                subject_tpl.format(TenKhach=ten, MaKhach=ma),
                                body_tpl.format(TenKhach=ten, MaKhach=ma, QR_IMAGE="{QR_IMAGE}"),
                                qr_map[qr_fname].getvalue()
                            )
                            ket_qua = "Đã gửi"
                        except Exception as e:
                            ket_qua = f"Lỗi: {e}"

                        logs.append({"MaKhach": ma, "TenKhach": ten, "Email": email, "KetQua": ket_qua})
                        progress_bar.progress(idx / total)
                        status_text.text(f"Đang gửi {idx}/{total}: {ten} ({ket_qua})")
                        time.sleep(delay_sec)

                st.success(f"Hoàn tất! Đã xử lý {len(logs)} email.")
                df_log = pd.DataFrame(logs)
                st.dataframe(df_log, use_container_width=True)
                st.download_button(
                    "Tải báo cáo kết quả (.csv)",
                    data=df_log.to_csv(index=False).encode("utf-8-sig"),
                    file_name="ket_qua_gui_mail.csv",
                    mime="text/csv"
                )
            except Exception as e:
                st.error(f"Không thể kết nối SMTP: {e}")
