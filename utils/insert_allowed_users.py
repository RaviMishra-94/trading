from pymongo import MongoClient

client = MongoClient('mongodb://localhost:27017/')  # replace with your MongoDB URI if needed

db = client.prateek_legs
collection = db.allowed_users

new_emails = [
    "user1@example.com",
    "2015ravimishra@gmail.com",
    "pratik1762006@gmail.com",
    "pratik1762012@gmail.com"
]

remove_emails = [

]

add_query = {
    "$addToSet": {
        "users": {
            "$each": new_emails
        }
    }
}

remove_query = {
    "$pull": {
        "users": {
            "$in": remove_emails
        }
    }
}

result_add = collection.update_one(
    {"_id": "legs123456"}, 
    add_query,
    upsert=True  
)

if result_add.upserted_id:
    print("Document created with ID:", result_add.upserted_id)
else:
    print("Document updated with new users added")

result_remove = collection.update_one(
    {"_id": "unique_document_id"}, 
    remove_query
)
if result_remove.modified_count > 0:
    print("Users removed from the document")
else:
    print("No users were removed from the document")
