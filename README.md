# OneUI Cloud

A local-first cloud-style file management web application built with Python Flask. Upload, view, download, and manage files with local MongoDB storage and optional MongoDB Atlas backup.

## Features

- 🗂️ **Web-based file management** - User-friendly interface for managing files
- 📤 **File upload** - Support for images, PDFs, documents, and more
- 📥 **File download** - Easy download of stored files
- 👁️ **Preview** - View images and PDFs directly in the browser
- 🔒 **Server-side encryption** - AES encryption for all stored files
- 💾 **Local MongoDB** - Fast local storage with GridFS
- ☁️ **Cloud backup** - Optional one-click backup to MongoDB Atlas
- 🔄 **Restore** - One-click restore from MongoDB Atlas backup

## Tech Stack

- **Backend**: Python 3, Flask
- **Database**: MongoDB (local + optional Atlas backup)
- **Storage**: GridFS
- **Security**: AES encryption
- **Frontend**: Jinja2 templates, CSS

## Requirements

- Python 3.8+
- MongoDB (local instance)
- Flask 2.3.4+
- pymongo 4.6.0+

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/OneUI_Cloud.git
cd OneUI_Cloud
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Set up environment variables:
```bash
cp .env.example .env
# Edit .env with your configuration
```

5. Ensure MongoDB is running locally on `localhost:27017`

6. Run the application:
```bash
python app.py
```

7. Open your browser and navigate to `http://localhost:5000`

## Configuration

Create a `.env` file in the project root with the following variables:

```
MONGO_URI=mongodb://localhost:27017
DATABASE_NAME=oneui_cloud_db
ENCRYPTION_KEY=your-256-bit-base64-encoded-key
MONGODB_ATLAS_URI=mongodb+srv://your-atlas-connection-string (optional)
```

## Usage

### Upload Files
1. Click the "Upload" button
2. Select files from your computer
3. Files are automatically encrypted and stored in MongoDB

### Download Files
- Click the download icon next to any file to retrieve it

### View Files
- Click on image or PDF files to preview them in the browser

### Backup to Atlas
- Use the backup button to sync all files to MongoDB Atlas

### Restore from Atlas
- Use the restore button to recover files from MongoDB Atlas

## Security

- All files are encrypted on the server using AES encryption
- Encryption keys are stored in environment variables
- Files are decrypted only when viewing or downloading

## Project Structure

```
OneUI_Cloud/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── .env                   # Environment variables (not committed)
├── .gitignore            # Git ignore rules
├── static/
│   └── style.css         # CSS styling
├── templates/
│   ├── index.html        # Main page
│   └── duplicates.html   # Duplicate files page
└── uploads/              # Temporary file storage
```

## License

This project is open source and available under the MIT License.

## Support

For issues and questions, please create an issue on GitHub.
