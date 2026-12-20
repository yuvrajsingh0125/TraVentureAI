from config import EFFECTIVE_MONGO_URI, MONGO_DB_NAME
from pymongo import MongoClient
import json

# Fix MongoDB Atlas SRV DNS resolution timeout on local Wi-Fi routers
try:
    import dns.resolver
    dns.resolver.default_resolver = dns.resolver.Resolver(configure=False)
    dns.resolver.default_resolver.nameservers = ['8.8.8.8', '8.8.4.4', '1.1.1.1']
except Exception:
    pass

# Database References to perform direct CRUD operations
mongo_client = MongoClient(EFFECTIVE_MONGO_URI)
db = mongo_client[MONGO_DB_NAME] if MONGO_DB_NAME else mongo_client.get_default_database(default='quotes_app')

itineraries_collection = db['itineraries']
sessions_collection = db['ai_sessions']
geocode_cache_collection = db['geocode_cache']


class DBHelper:

    def __init__(self, db_name=None):
        
        self.client = MongoClient(EFFECTIVE_MONGO_URI)
        self.db = self.client[db_name] if db_name else self.client.get_default_database(default='quotes_app')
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