from flask import Flask, render_template, request, redirect, url_for, send_file, jsonify
from pymongo import MongoClient
from bson import ObjectId
import gridfs
import os
from datetime import datetime, timezone
from io import BytesIO
import zipfile
import tempfile
from PIL import Image, ExifTags
from routes.tags import tags_bp
from db import db, fs, tags_collection

app = Flask(__name__)
app.register_blueprint(tags_bp)

def human_readable_size(size_bytes):
    if size_bytes is None:
        return "0 B"

    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024

    return f"{size_bytes:.2f} PB"

app.jinja_env.filters['filesize'] = human_readable_size




print("✅ Connected to local MongoDB successfully")
print("✅ GridFS bucket initialized")
print("✅ Tags collection initialized")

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
                'original_created_at': grid_file.metadata.get('original_created_at') if grid_file.metadata else None,
                'uploaded_at': grid_file.metadata.get('uploaded_at') if grid_file.metadata else None,
                'tags': grid_file.metadata.get('tags') if grid_file.metadata else None
            }
            files_list.append(file_info)
        print(f"✅ Retrieved {len(files_list)} files from GridFS")
    except Exception as e:
        print(f"❌ Error retrieving files: {e}")
    return files_list


def extract_original_created_at(file_storage, content_type):
    """
    Extract original creation date from EXIF (JPEG only).
    Returns datetime (UTC) or None.
    """

    if content_type not in ("image/jpeg", "image/jpg"):
        return None  # PNG, WEBP, etc → skip safely

    try:
        # ✅ Read file into memory buffer
        file_bytes = file_storage.read()
        file_storage.seek(0)  # reset stream for GridFS

        img = Image.open(BytesIO(file_bytes))
        exif = img.getexif()

        if not exif:
            return None

        # Reverse EXIF tag map
        exif_data = {
            ExifTags.TAGS.get(tag_id, tag_id): value
            for tag_id, value in exif.items()
        }

        for key in ("DateTimeOriginal", "CreateDate", "DateTimeDigitized"):
            date_str = exif_data.get(key)
            if isinstance(date_str, str):
                dt = datetime.strptime(date_str, "%Y:%m:%d %H:%M:%S")
                return dt.replace(tzinfo=timezone.utc)

        return None

    except Exception as e:
        print(f"⚠️ EXIF extraction failed: {e}")
        return None


@app.route('/')
def index():
    files = get_all_files()
    total_files = len(files)
    total_storage = sum(file['file_size_bytes'] for file in files) if files else 0
    message = request.args.get('message')
    message_type = request.args.get('message_type')
    return render_template('index.html',active_tab='home', files=files, total_files=total_files, total_storage=total_storage, message=message, message_type=message_type)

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

            # Extract original creation date
            original_created_at = extract_original_created_at(file.stream, file.content_type)
            
            metadata = {
                'original_created_at': original_created_at,
                'uploaded_at': datetime.now(timezone.utc),
                'file_size_bytes': file_size,
                'tags': []
            }

            file_id = fs.put(
                file,
                filename=file.filename,
                content_type=file.content_type,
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

# @app.route('/api/tags')
# def get_tags():
#     """Return all tags sorted alphabetically"""
#     tags = list(tags_collection.find({}, {'_id': 0, 'name': 1}).sort('name', 1))
#     return jsonify(tags)

# @app.route('/api/tags', methods=['POST'])
# def create_tag():
#     """Create a new tag if it doesn't exist"""
#     data = request.get_json()
#     name = data.get('name', '').strip().lower()
#     if not name:
#         return jsonify({'error': 'Tag name required'}), 400
    
#     normalized = name.lower()
#     existing = tags_collection.find_one({'normalized': normalized})
#     if existing:
#         return jsonify({'name': existing['name']}), 200
    
#     tag_doc = {
#         'name': name,
#         'normalized': normalized,
#         'created_at': datetime.now(timezone.utc),
#         'usage_count': 0
#     }
#     tags_collection.insert_one(tag_doc)
#     return jsonify({'name': name}), 201

# @app.route('/api/files/<file_id>/tags', methods=['POST'])
# def update_file_tags(file_id):
#     data = request.get_json()
#     action = data.get('action')
#     tag_name = data.get('tag_name', '').strip().lower()

#     if not tag_name or action not in ['add', 'remove']:
#         return jsonify({'error': 'Invalid data'}), 400

#     # Ensure metadata exists
#     db.fs.files.update_one(
#         {'_id': ObjectId(file_id)},
#         {'$setOnInsert': {'metadata': {}}}
#     )

#     if action == 'add':
#         # Ensure tag exists
#         if not tags_collection.find_one({'normalized': tag_name}):
#             tags_collection.insert_one({
#                 'name': tag_name,
#                 'normalized': tag_name,
#                 'created_at': datetime.now(timezone.utc)
#             })

#         db.fs.files.update_one(
#             {'_id': ObjectId(file_id)},
#             {'$addToSet': {'metadata.tags': tag_name}}
#         )

#     elif action == 'remove':
#         db.fs.files.update_one(
#             {'_id': ObjectId(file_id)},
#             {'$pull': {'metadata.tags': tag_name}}
#         )

#     return jsonify({'success': True})




@app.route('/api/files/<file_id>/rename', methods=['POST'])
def rename_file(file_id):
    data = request.get_json() or {}
    new_filename = data.get('new_filename', '').strip()
    if not new_filename:
        return jsonify({'error': 'Filename is required'}), 400

    try:
        result = db.fs.files.update_one(
            {'_id': ObjectId(file_id)},
            {'$set': {'filename': new_filename}}
        )
        if result.matched_count == 0:
            return jsonify({'error': 'File not found'}), 404
        return jsonify({'success': True, 'new_filename': new_filename})
    except Exception as e:
        print(f"❌ Error renaming file {file_id}: {e}")
        return jsonify({'error': 'Rename failed'}), 500




@app.route('/tags')
def tags():
    return render_template('tags.html', active_tab='tags')


@app.route('/cloud')
def cloud():
    return render_template('cloud.html', active_tab='cloud')


@app.route('/menu')
def menu():
    return render_template('menu.html', active_tab='menu')


if __name__ == '__main__':
    app.run(debug=True, port=5050)
