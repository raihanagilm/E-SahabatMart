from app import create_app

# Buat instance aplikasi
app = create_app()

# Handler untuk Vercel (tidak perlu app.run() karena Vercel yang menjalankannya)
if __name__ == '__main__':
    app.run(debug=True)