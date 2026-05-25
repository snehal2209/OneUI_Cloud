from pymongo import MongoClient
import gridfs

client = MongoClient('localhost', 27017)
db = client['oneui_cloud_db']
fs = gridfs.GridFS(db)
tags_collection = db['tags']