from flask import Blueprint, request, jsonify
from bson import ObjectId
from datetime import datetime, timezone
from db import db, tags_collection

tags_bp = Blueprint('tags', __name__)

@tags_bp.route('/api/tags', methods=['DELETE'])
def delete_tag():
    data = request.get_json() or {}
    name = data.get('name', '').strip().lower()

    if not name:
        return jsonify({'error': 'Tag name required'}), 400

    normalized = name.lower()

    deleted = tags_collection.delete_one({'normalized': normalized})

    if deleted.deleted_count == 0:
        return jsonify({'error': 'Tag not found'}), 404

    db.fs.files.update_many(
        {},
        {
            '$pull': {
                'metadata.tags': name
            }
        }
    )

    return jsonify({'success': True})




@tags_bp.route('/api/tags', methods=['POST'])
def create_tag():
    """Create a new tag if it doesn't exist"""
    data = request.get_json()
    name = data.get('name', '').strip().lower()
    if not name:
        return jsonify({'error': 'Tag name required'}), 400
    
    normalized = name.lower()
    existing = tags_collection.find_one({'normalized': normalized})
    if existing:
        return jsonify({'name': existing['name']}), 200
    
    tag_doc = {
        'name': name,
        'normalized': normalized,
        'created_at': datetime.now(timezone.utc),
        'usage_count': 0
    }
    tags_collection.insert_one(tag_doc)
    return jsonify({'name': name}), 201



@tags_bp.route('/api/files/<file_id>/tags', methods=['POST'])
def update_file_tags(file_id):
    """Add or remove tags from a file"""
    data = request.get_json()
    action = data.get('action')
    tag_name = data.get('tag_name', '').strip()
    if not tag_name or action not in ['add', 'remove']:
        return jsonify({'error': 'Invalid data'}), 400
    
    normalized = tag_name.lower()
    if action == 'add':
        # Ensure tag exists
        existing = tags_collection.find_one({'normalized': normalized})
        if not existing:
            tag_doc = {
                'name': tag_name,
                'normalized': normalized,
                'created_at': datetime.now(timezone.utc),
                'usage_count': 0
            }
            tags_collection.insert_one(tag_doc)
        
        # Add to file metadata
        db.fs.files.update_one(
            {'_id': ObjectId(file_id)},
            {'$addToSet': {'metadata.tags': tag_name}}
        )
        # Increment usage
        tags_collection.update_one(
            {'normalized': normalized},
            
        )
    elif action == 'remove':
        # Remove from file
        db.fs.files.update_one(
            {'_id': ObjectId(file_id)},
            {'$pull': {'metadata.tags': tag_name}}
        )
        # Decrement usage
        tags_collection.update_one(
            {'normalized': normalized},
            
        )
    
    return jsonify({'success': True})

@tags_bp.route('/api/tags', methods=['GET'])
def get_tags():
    tags = list(tags_collection.find())

    result = []

    for tag in tags:
        name = tag.get("name")

        # count usage in files
        count = db.fs.files.count_documents({
            "metadata.tags": name
        })

        result.append({
            "name": name,
            "usage_count": count
        })

    return jsonify(result)
