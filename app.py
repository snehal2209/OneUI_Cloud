from flask import Flask, render_template, request, redirect, url_for, send_file
from pymongo import MongoClient
from bson import ObjectId
import gridfs
import os
from datetime import datetime
from io import BytesIO
import zipfile
import tempfile

app = Flask(__name__)

# MongoDB connection setup
client = MongoClient('localhost', 27017)
db = client['oneui_cloud_db']
fs = gridfs.GridFS(db)

print("✅ Connected to local MongoDB successfully")
print("✅ GridFS bucket initialized")

def get_all_files():
    """Retrieve all files from GridFS with metadata"""
    files_list = []
    try:
        for grid_file in fs.find().sort('uploadDate', -1):
            file_info = {
                'file_id': str(grid_file._id),
                'filename': grid_file.filename,
                'file_size_bytes': grid_file.length,
                'upload_date': grid_file.upload_date,
                'content_type': grid_file.content_type,
                'tags': grid_file.metadata.get('tags') if grid_file.metadata else None
            }
            files_list.append(file_info)
        print(f"✅ Retrieved {len(files_list)} files from GridFS")
    except Exception as e:
        print(f"❌ Error retrieving files: {e}")
    return files_list

@app.route('/')
def index():
    files = get_all_files()
    total_files = len(files)
    total_storage = sum(file['file_size_bytes'] for file in files) if files else 0
    message = request.args.get('message')
    message_type = request.args.get('message_type')
    return render_template('index.html', files=files, total_files=total_files, total_storage=total_storage, message=message, message_type=message_type)

@app.route('/upload', methods=['POST'])
def upload_file():
    uploaded_files = request.files.getlist('file')
    if not uploaded_files:
        return redirect(url_for('index', message='No files selected for upload', message_type='error'))

    duplicates = []
    uploaded_count = 0
    for file in uploaded_files:
        if file.filename == '':
            continue

        if fs.exists({'filename': file.filename}):
            existing_file = fs.find_one({'filename': file.filename})
            duplicates.append({
                'filename': file.filename,
                'content_type': file.content_type,
                'existing_upload_date': existing_file.upload_date if existing_file else None,
                'existing_size_bytes': existing_file.length if existing_file else None
            })
            continue

        try:
            # Determine file size if not provided
            file_size = file.content_length
            if file_size is None:
                file.stream.seek(0, os.SEEK_END)
                file_size = file.stream.tell()
                file.stream.seek(0)

            metadata = {
                'original_created_at': datetime.utcnow(),
                'file_size_bytes': file_size,
                'tags': None
            }

            file_id = fs.put(
                file,
                filename=file.filename,
                content_type=file.content_type,
                upload_date=datetime.utcnow(),
                metadata=metadata
            )
            uploaded_count += 1
            print(f"✅ File '{file.filename}' stored in GridFS with ID: {file_id}")

        except Exception as e:
            print(f"❌ Error uploading file '{file.filename}': {e}")
            duplicates.append({
                'filename': file.filename,
                'content_type': file.content_type,
                'existing_upload_date': None,
                'existing_size_bytes': None,
                'error': str(e)
            })

    if duplicates:
        return render_template('duplicates.html', duplicates=duplicates, uploaded_count=uploaded_count, message_type='warning')

    return redirect(url_for('index', message=f'{uploaded_count} file(s) uploaded successfully!', message_type='success'))

@app.route('/delete', methods=['POST'])
def delete_files():
    file_ids = request.form.getlist('file_ids')
    if not file_ids:
        return redirect(url_for('index'))

    deleted_count = 0
    for file_id in file_ids:
        try:
            fs.delete(ObjectId(file_id))
            deleted_count += 1
            print(f"🗑️ Deleted file with ID: {file_id}")
        except Exception as e:
            print(f"❌ Error deleting file {file_id}: {e}")

    return redirect(url_for('index', message=f'{deleted_count} file(s) deleted successfully.', message_type='success'))

@app.route('/download', methods=['POST'])
def download_files():
    file_ids = request.form.getlist('file_ids')
    if not file_ids:
        return redirect(url_for('index', message='No files selected for download', message_type='error'))

    try:
        # If only one file, download it directly
        if len(file_ids) == 1:
            file_obj = fs.get(ObjectId(file_ids[0]))
            return send_file(
                BytesIO(file_obj.read()),
                mimetype=file_obj.content_type,
                as_attachment=True,
                download_name=file_obj.filename
            )
        
        # Multiple files - create a ZIP archive
        else:
            zip_buffer = BytesIO()
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                for file_id in file_ids:
                    try:
                        file_obj = fs.get(ObjectId(file_id))
                        file_data = file_obj.read()
                        zip_file.writestr(file_obj.filename, file_data)
                        print(f"📦 Added '{file_obj.filename}' to download ZIP")
                    except Exception as e:
                        print(f"❌ Error adding file {file_id} to ZIP: {e}")
            
            zip_buffer.seek(0)
            return send_file(
                zip_buffer,
                mimetype='application/zip',
                as_attachment=True,
                download_name='files.zip'
            )
    
    except Exception as e:
        print(f"❌ Error during download: {e}")
        return redirect(url_for('index', message='Error downloading files', message_type='error'))


@app.route('/serve/<file_id>')
def serve_file(file_id):
    """Serve file from GridFS for preview or download"""
    try:
        file_obj = fs.get(ObjectId(file_id))
        return send_file(
            BytesIO(file_obj.read()),
            mimetype=file_obj.content_type,
            as_attachment=False,
            download_name=file_obj.filename
        )
    except Exception as e:
        print(f"❌ Error serving file: {e}")
        return 'File not found', 404

if __name__ == '__main__':
    app.run(debug=True, port=5050)
