from databases import tasks_collection, contact_collection
import datetime
from config import elevenlabs_client, ELEVENLABS_AGENT_ID, ELEVENLABS_PHONE_NUMBER_ID


def execute_pending_calls():
    result = []
    for task in tasks_collection.find(
        {'status':'pending','action':'call'}):
        print(f"This is task : {task}")
        contact = contact_collection.find_one({'name':task['name'].lower()})
        if not contact:
            tasks_collection.update_one(
                {'_id':task['_id']},
                {
                    '$set':{
                        'status':'failed',
                        'error':'Contact not found'
                    }
                }
            )
            result.append(f'Call failed for task {task["title"]} because contact not found.')
        
        else:
            print(f"This is contact : {contact}")
            #elevenlabs client request here
            response = elevenlabs_client.conversational_ai.twilio.outbound_call(
                agent_id=ELEVENLABS_AGENT_ID,
                agent_phone_number_id=ELEVENLABS_PHONE_NUMBER_ID,
                to_number=contact['phone_number']
                # conversation_initiation_client_data={
                #     'dynamic_variables':{
                #         'contact_name':task['name'],
                #         'task_summary':task['description'],
                #     }
                # }
            )
            tasks_collection.update_one(
                            {'_id': task['_id']},
                            {'$set': {'status': 'calling', 'called_at': datetime.datetime.now(),'conversation_id':response.conversation_id}}
                        )
            result.append(f"Call placed for {task['title']} to {contact['name']} at {contact['phone_number']}")
    
    return result if result else ['No Pending Calls']
            


def fetch_conversation_status():
    result = []
    for task in tasks_collection.find(
        {'status':'calling','action':'call'}):
        print(f"This is task : {task}")

        conversation = elevenlabs_client.conversational_ai.conversations.get(task['conversation_id'])
        print(f"This is response : {conversation}")
        result.append(conversation.status)

        if conversation.status == 'done':
            tasks_collection.update_one(
                {'_id':task['_id']},
                {
                    '$set':{
                        'status':'completed',
                        # 'transcript':conversation.transcript
                    }
                }
            )
        else:
            tasks_collection.update_one(
                {'_id':task['_id']},
                {
                    '$set':{
                        'status':'pending'
                    }
                }
            )

    for task in tasks_collection.find(
        {'status':'completed','action':'call'}):
        result.append(f"Task completed: {task['title']} -- {task['description']}")
    return result