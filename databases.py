from config import MONGODB_URI
from pymongo import MongoClient
import json

# Fix MongoDB Atlas SRV DNS resolution timeout on local Wi-Fi routers
try:
    import dns.resolver
    dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
    dns.resolver.default_resolver.nameservers = ['8.8.8.8', '8.8.4.4', '1.1.1.1']
except Exception:
    pass

# Database References to perfrom direct CRUD operation
mongo_client = MongoClient(MONGODB_URI)
db = mongo_client['traventureai']


class DBHelper:

    def __init__(self, db_name='traventureai'):
        
        self.client = MongoClient(MONGODB_URI)
        self.db = self.client[db_name]
        print('[DBHelper] Connection Created')

    def select_collection(self, collection_name='users'):
        self.collection = self.db[collection_name]
        print('[DBHelper] Collection Selected:"', collection_name)

    def save(self, document):
       inserted_id = self.collection.insert_one(document)
       print('[DBHelper] Document Saved. Id is:', inserted_id)
       
    def save_many(self,document):
       inserted_id = self.collection.insert_many(document)


    def retrieve(self,condition=None):
        result = self.collection.find(condition)

        documents = []

        for document in result:
            documents.append(document)

        return documents

    def update(self,condition= None , document_to_update= None):#updae can also be update_many
        result = self.collection.update_one(
            condition,
            {
                '$set': document_to_update
            }
        )
        print(f'document Updated ', result)#          add result.modified_count and matched_count for better results
        return result
        
    
    def delete(self,condition):
        result = self.collection.delete_one(condition)
        print(f'Document Deleted ' , result)#delete can be delete_one or also delete_many
        
        if result.deleted_count > 0:
            return True
        else:
            return False
        

def save_contacts():
    file = open('contacts.json',"r")
    contacts = file.read()
    contacts_dictionary = json.loads(contacts)
    print(contacts_dictionary,type(contacts_dictionary))
    #capture list of contacts from JSON
    contacts_to_save = contacts_dictionary['contacts']

    db = DBHelper()
    db.select_collection('Contacts')
    db.save_many(contacts_to_save)
# db_helper = DBHelper('streamlit-agent')
# db_helper.select_collection('tasks')

# db_helper.retrieve()

# for detailed information check session13_CRUD.py