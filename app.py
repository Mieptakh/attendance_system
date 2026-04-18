import os
import qrcode
import pandas as pd
from flask import Flask, render_template, request, flash, redirect, url_for, send_file, session, jsonify
from flask_cors import CORS
from datetime import datetime
from PIL import Image
from pyzbar.pyzbar import decode
import cv2
import time
from calendar import monthrange
from collections import defaultdict
from datetime import datetime, date
from flask import send_file, abort

app = Flask(__name__)
CORS(app)
app.secret_key = os.getenv("SECRET_KEY", "default_secret_key")

def get_csv_filename():
    date_str = datetime.now().strftime('%Y-%m-%d')
    return f'detected_qr_codes_{date_str}.csv'

def init_csv():
    csv_filename = get_csv_filename()
    if not os.path.exists(csv_filename):
        detected_qr_codes_df = pd.DataFrame(columns=['qr_code', 'timestamp'])
        detected_qr_codes_df.to_csv(csv_filename, index=False)
        print(f"Created '{csv_filename}' with columns: qr_code, timestamp")

def get_detected_qr_codes_df():
    csv_filename = get_csv_filename()
    if os.path.exists(csv_filename):
        return pd.read_csv(csv_filename)
    return pd.DataFrame(columns=['qr_code', 'timestamp'])

def save_detected_qr_codes_df(df):
    csv_filename = get_csv_filename()
    df.to_csv(csv_filename, index=False)

@app.route('/')
def index():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('user_dashboard'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if username == 'admin' and password == 'admin1234':
            session['logged_in'] = True
            session['role'] = 'admin'
            flash('Login successful!', 'success')
            return redirect(url_for('admin_dashboard'))
        elif username == 'user' and password == 'user1234':
            session['logged_in'] = True
            session['role'] = 'user'
            flash('Login successful!', 'success')
            return redirect(url_for('user_dashboard'))
        flash('Invalid username or password.', 'danger')
    
    return render_template('login.html')

@app.route('/admin-dashboard')
def admin_dashboard():
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))
    return render_template('admin_dashboard.html')

@app.route('/user-dashboard')
def user_dashboard():
    if not session.get('logged_in') or session.get('role') != 'user':
        return redirect(url_for('login'))
    return render_template('user_dashboard.html')

@app.route('/generate', methods=['GET', 'POST'])
def generate():
    if not session.get('logged_in'):
        return redirect(url_for('login'))

    if session.get('role') == 'admin':
        if request.method == 'POST':
            names_str = request.form['names']
            class_name = request.form['class']
            absen_start = int(request.form['absen_start'])

            names = [name.strip() for name in names_str.split(',') if name.strip()]

            if not names:
                flash('Names cannot be empty.', 'danger')
                return redirect(url_for('generate'))

            qr_code_dir = 'static/qrcodes'
            os.makedirs(qr_code_dir, exist_ok=True)

            for i, name in enumerate(names):
                absen = absen_start + i
                qr_data = f"{name} - {class_name} - {absen}"
                qr_code_path = os.path.join(qr_code_dir, f"{name.replace(' ', '_')}.png")

                qr = qrcode.QRCode(
                    version=1,
                    error_correction=qrcode.constants.ERROR_CORRECT_H,
                    box_size=20,  # Increased box size for higher resolution
                    border=4,
                )
                qr.add_data(qr_data)
                qr.make(fit=True)

                # Use custom colors for the QR code
                qr_img = qr.make_image(fill_color="black", back_color="white").convert('RGBA')

                qr_img.save(qr_code_path)

            flash('Custom QR Codes successfully generated!', 'success')
            return render_template('generate.html', generated=True, names=names)

        available_classes = ['10A', '10B', '10C', '12 IPA 1', '12 IPA 2', '12 IPS 1', '12 IPS 2']
        return render_template('generate.html', available_classes=available_classes, is_admin=True)

    elif session.get('role') == 'user':
        if request.method == 'POST':
            name = request.form['name']
            class_name = request.form['class']
            absen = request.form['absen']

            if not name:
                flash('Name cannot be empty.', 'danger')
                return redirect(url_for('generate'))

            qr_code_dir = 'static/qrcodes'
            os.makedirs(qr_code_dir, exist_ok=True)

            qr_data = f"{name} - {class_name} - {absen}"
            qr_code_path = os.path.join(qr_code_dir, f"{name.replace(' ', '_')}.png")

            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_H,
                box_size=20,  # Increased box size for higher resolution
                border=4,
            )
            qr.add_data(qr_data)
            qr.make(fit=True)

            # Use custom colors for the QR code
            qr_img = qr.make_image(fill_color="black", back_color="white").convert('RGBA')

            qr_img.save(qr_code_path)

            flash('Custom QR Code successfully generated!', 'success')
            return render_template('generate.html', generated=True, name=name)

        available_classes = ['10A', '10B', '10C', '11A', '11B', '11C', '11D']
        return render_template('generate.html', available_classes=available_classes)

@app.route('/scan', methods=['GET', 'POST'])
def scan():
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))

    if request.method == 'POST':
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            flash('Could not open webcam.', 'error')
            return redirect(url_for('admin_dashboard'))

        time.sleep(2)
        cv2.namedWindow('Scan QR Code', cv2.WINDOW_AUTOSIZE)

        try:
            detected_qr_codes_df = get_detected_qr_codes_df()
            scanned_qr_codes = set(detected_qr_codes_df['qr_code'].tolist())

            valid_qr_codes = set()
            qr_code_dir = 'static/qrcodes'
            for filename in os.listdir(qr_code_dir):
                if filename.endswith('.png'):
                    qr_code_path = os.path.join(qr_code_dir, filename)
                    with Image.open(qr_code_path) as img:
                        decoded_objects = decode(img)
                        for obj in decoded_objects:
                            valid_qr_codes.add(obj.data.decode('utf-8'))

            while True:
                ret, frame = cap.read()
                if not ret:
                    flash('Failed to capture image.', 'error')
                    break
                
                decoded_objects = decode(frame)
                for obj in decoded_objects:
                    qr_code_data = obj.data.decode('utf-8')
                    print(f"Detected QR code data: {qr_code_data}")

                    if qr_code_data in valid_qr_codes and qr_code_data not in scanned_qr_codes:
                        now = datetime.now()
                        timestamp = now.strftime('%Y-%m-%d %H:%M:%S')

                        new_row = pd.DataFrame({'qr_code': [qr_code_data], 'timestamp': [timestamp]})
                        detected_qr_codes_df = pd.concat([detected_qr_codes_df, new_row], ignore_index=True)
                        save_detected_qr_codes_df(detected_qr_codes_df)

                        scanned_qr_codes.add(qr_code_data)
                        flash('QR code scanned successfully!', 'success')
                    
                    break

                cv2.imshow('Scan QR Code', frame)
                
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
        
        finally:
            cap.release()
            cv2.destroyAllWindows()

        return redirect(url_for('admin_dashboard'))

    return render_template('scan.html')

@app.route('/export', methods=['GET'])
def export():
    detected_qr_codes_df = get_detected_qr_codes_df()
    export_path = get_csv_filename()
    save_detected_qr_codes_df(detected_qr_codes_df)
    
    return send_file(export_path, as_attachment=True)

from collections import Counter

@app.route('/manage-qrcodes', methods=['GET', 'POST'])
def manage_qrcodes():
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))

    qr_code_dir = 'static/qrcodes'
    os.makedirs(qr_code_dir, exist_ok=True)

    if request.method == 'POST':
        filename_to_delete = request.form.get('filename')
        filepath = os.path.join(qr_code_dir, filename_to_delete)

        if os.path.exists(filepath):
            os.remove(filepath)
            flash(f'QR Code "{filename_to_delete}" berhasil dihapus.', 'success')
        else:
            flash('QR Code tidak ditemukan.', 'danger')

        return redirect(url_for('manage_qrcodes'))

    # Dapatkan daftar QR Code yang ada
    qr_codes = [
        f for f in os.listdir(qr_code_dir)
        if f.endswith('.png')
    ]

    return render_template('manage_qrcodes.html', qr_codes=qr_codes)


@app.route('/records')
def records():
    # Autentikasi admin
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))

    # Tanggal yang dipilih, default: hari ini
    date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    csv_filename = f'detected_qr_codes_{date_str}.csv'
    current_date = date_str

    records = []
    on_time_count = 0
    late_count = 0
    status_counter = {
        'Tepat Waktu': Counter(),
        'Terlambat': Counter()
    }

    latest_late = "Belum Ada"
    latest_time = datetime.min

    if os.path.exists(csv_filename):
        try:
            df = pd.read_csv(csv_filename)

            if 'timestamp' in df.columns and 'qr_code' in df.columns:

                def categorize_status(timestamp_str):
                    try:
                        scan_time = datetime.strptime(timestamp_str.strip(), "%Y-%m-%d %H:%M:%S").time()
                        batas_waktu = datetime.strptime("07:30:00", "%H:%M:%S").time()
                        return "Tepat Waktu" if scan_time <= batas_waktu else "Terlambat"
                    except Exception:
                        return "Tidak Valid"

                df['status'] = df['timestamp'].apply(categorize_status)

                # Statistik jumlah tepat waktu & terlambat
                on_time_count = int((df['status'] == 'Tepat Waktu').sum())
                late_count = int((df['status'] == 'Terlambat').sum())

                # Hitung per siswa + cari keterlambatan terbaru
                for _, row in df.iterrows():
                    qr = row['qr_code']
                    status = row['status']
                    if status in status_counter:
                        status_counter[status][qr] += 1
                    if status == 'Terlambat':
                        try:
                            ts = datetime.strptime(row['timestamp'], "%Y-%m-%d %H:%M:%S")
                            if ts > latest_time:
                                latest_time = ts
                                latest_late = qr
                        except:
                            continue

                records = df.to_dict(orient='records')

        except Exception as e:
            print(f"Error membaca CSV {csv_filename}: {e}")

    # Data chart jumlah scan harian
    chart_data = {}
    for filename in os.listdir('.'):
        if filename.startswith('detected_qr_codes_') and filename.endswith('.csv'):
            try:
                file_date = filename[len('detected_qr_codes_'):-len('.csv')]
                temp_df = pd.read_csv(filename)
                chart_data[file_date] = int(len(temp_df))
            except Exception as e:
                print(f"Error membaca CSV {filename}: {e}")

    # Statistik status hari ini
    scan_status_stats = {
        'Tepat Waktu': on_time_count,
        'Terlambat': late_count
    }

    # Ranking siswa
    most_on_time = status_counter['Tepat Waktu'].most_common(1)
    most_late = status_counter['Terlambat'].most_common(1)

    return render_template(
        'records.html',
        records=records,
        current_date=current_date,
        chart_data=chart_data,
        scan_status_stats=scan_status_stats,
        most_on_time=most_on_time[0][0] if most_on_time else "Belum Ada",
        most_late=most_late[0][0] if most_late else "Belum Ada",
        latest_late=latest_late
    )
@app.route('/download_csv')
def download_csv():
    # Cek autentikasi sama seperti di /records kalau perlu
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))

    date_str = request.args.get('date', datetime.now().strftime('%Y-%m-%d'))
    csv_filename = f'detected_qr_codes_{date_str}.csv'

    if os.path.exists(csv_filename):
        try:
            return send_file(csv_filename, as_attachment=True)
        except Exception as e:
            print(f"Error saat kirim file CSV: {e}")
            abort(500)
    else:
        abort(404)

@app.route('/history-monthly', methods=['GET'])
def history_monthly():
    if not session.get('logged_in') or session.get('role') != 'admin':
        return redirect(url_for('login'))

    # Ambil parameter bulan dan tahun dari query string, default: sekarang
    year = int(request.args.get('year', datetime.now().year))
    month = int(request.args.get('month', datetime.now().month))

    # Hitung total hari di bulan & tanggal hari ini
    total_days_in_month = monthrange(year, month)[1]
    today = datetime.now().date()

    # Batas scan tepat waktu
    batas_waktu = datetime.strptime("07:30:00", "%H:%M:%S").time()

    # Struktur data histori
    histori = defaultdict(lambda: {'Tepat Waktu': 0, 'Terlambat': 0, 'Tidak Hadir': 0})

    # Ambil semua nama siswa dari folder QR Code
    siswa_set = set()
    qr_folder = 'static/qrcodes'
    os.makedirs(qr_folder, exist_ok=True)

    for filename in os.listdir(qr_folder):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            try:
                nama_siswa = filename.split('.')[0].split(' - ')[0].strip()
                siswa_set.add(nama_siswa)
            except Exception as e:
                print(f"Error membaca nama siswa dari file {filename}: {e}")

    # Proses file absensi harian
    for day in range(1, total_days_in_month + 1):
        date_obj = date(year, month, day)
        if date_obj > today:
            continue  # Lewati tanggal masa depan

        date_str = f"{year}-{month:02d}-{day:02d}"
        csv_filename = f'detected_qr_codes_{date_str}.csv'

        if os.path.exists(csv_filename):
            try:
                df = pd.read_csv(csv_filename)

                if 'qr_code' in df.columns and 'timestamp' in df.columns:
                    for _, row in df.iterrows():
                        qr_code_data = row['qr_code'].split(' - ')
                        if not qr_code_data:
                            continue
                        nama = qr_code_data[0].strip()
                        siswa_set.add(nama)

                        scan_time = datetime.strptime(row['timestamp'], "%Y-%m-%d %H:%M:%S").time()
                        if scan_time <= batas_waktu:
                            histori[nama]['Tepat Waktu'] += 1
                        else:
                            histori[nama]['Terlambat'] += 1
            except Exception as e:
                print(f"Error membaca file {csv_filename}: {e}")

    # Hitung total hari aktif (sampai hari ini)
    hari_aktif = sum(1 for d in range(1, total_days_in_month + 1) if date(year, month, d) <= today)

    for siswa in siswa_set:
        hadir = histori[siswa]['Tepat Waktu'] + histori[siswa]['Terlambat']
        histori[siswa]['Tidak Hadir'] = max(hari_aktif - hadir, 0)

    # Dropdown tahun dan bulan
    now = date.today()
    years = list(range(now.year - 1, now.year + 2))
    months = list(range(1, 13))

    return render_template(
        'history_monthly.html',
        histori=histori,
        month=month,
        year=year,
        total_days=hari_aktif,
        months=months,
        years=years
    )

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('role', None)
    flash('You have been logged out.', 'success')
    return redirect(url_for('login'))

if __name__ == '__main__':
    init_csv()
    # port=5001 bypasses the macOS Port 5000 conflict
    app.run(host='0.0.0.0', port=5001, debug=True)