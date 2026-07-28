# app.py (Khusus untuk development lokal)
from app import create_app

app = create_app()

if __name__ == '__main__':
    # Menjalankan server lokal di port 5000
    app.run(debug=True, host='0.0.0.0', port=5000)