from databases import DBHelper
from config import openai_client
import datetime
import json
import random

db_helper = DBHelper()
db_helper.select_collection('tasks')

# 1. save function
def save_task(task):
    # Adding 2 more keys in task
    task['status'] = 'pending'
    task['created_at'] = datetime.datetime.now()
    db_helper.save(task)

    result = (
        f"Task saved successfully as **pending** \n\n",
        f"**Action** {task['action']} \n\n",
        f"**Title** {task['title']} \n\n",
        f"**Description** {task['description']} \n\n"
    )

    return result


# 2. Define a list of callable tools for the model
tools= [
    {
        'type':'function',
        'name':'save_task',
        'description':"Save the task in MongoDB Atlas",
        'parameters':{
            'type':'object',
            'properties':{
                "title": {
                    "type": "string",
                    "description": "Title of the Task",
                },
                "description": {
                    "type": "string",
                    "description": "Description of the Task",
                },
                "action": {
                    "type": "string",
                    "description": "Action of the Task can be call, message or email",
                },
                "assignee_name": {
                    "type": "string",
                    "description": "Name of the contact person who will perfrom this Task",
                },
                "assignee_contact": {
                    "type": "string",
                    "description": "Phone or email or any other type of valid medium of contact of the person who will perfrom this Task",
                }
            },
            'required':["title", "description", "action", "assignee_name", "assignee_contact"],
        },
    },
    {
        'type':"function",
        'name':"list_tasks",
        'description':"Retrieve tasks from MongoDB. If a title is provided, return matching tasks. Otherwise return all tasks.",
        'parameters':{
            'type':'object',
            'properties':{
                "title":{
                    "type":"string",
                    "description":"Title of the Task"
                },
                "description": {
                    "type": "string",
                    "description": "Description of the Task",
                },
                "action": {
                    "type": "string",
                    "description": "Action of the Task can be call, message or email",
                },
                "assignee_name": {
                    "type": "string",
                    "description": "Name of the contact person who will perfrom this Task",
                },
                "assignee_contact": {
                    "type": "string",
                    "description": "Phone or email or any other type of valid medium of contact of the person who will perfrom this Task",
                }
            }
        }
    },
    {
        'type':"function",
        'name':"update_task",
        'description':"Update tasks in MongoDB Atlas. If a title is provided, update matching tasks. Otherwise return an error message.",
        'parameters':{
            'type':'object',
            'properties':{
                "title":{
                    "type":"string",
                    "description":"Title of the Task to be updated"
                },
                "description": {
                    "type": "string",
                    "description": "Updated description of the Task",
                },
                "action": {
                    "type": "string",
                    "description": "Updated Action of the Task",
                },
                "assignee_name": {
                    "type": "string",
                    "description": "Updated Name of the contact person who will perfrom this Task",
                },
                "assignee_contact": {
                    "type": "string",
                    "description": "Updated Phone or email or any other type of valid medium of contact of the person who will perfrom this Task",
                }
            },
            'required':["title"],
        }
    },
    {
        'type':"function",
        'name':"delete_task",
        'description':"Delete tasks from MongoDB Atlas. If a title is provided, delete matching tasks. Otherwise return an error message.",
        'parameters':{
            'type':'object',
            'properties':{
                "title":{
                    "type":"string",
                    "description":"Title of the Task to be deleted"
                },
                "description": {
                    "type": "string",
                    "description": "Description of the Task",
                },
                "action": {
                    "type": "string",
                    "description": "Action of the Task",
                },
                "assignee_name": {
                    "type": "string",
                    "description": "Name of the contact person who will perfrom this Task",
                },
                "assignee_contact": {
                    "type": "string",
                    "description": "Phone or email or any other type of valid medium of contact of the person who will perfrom this Task",
                }
            },
            'required':["title"]
        }
    }
] 


def agentic_task(input_list):
    # to pass data to the LLM and initialize the calling
    response = openai_client.responses.create(
        model = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        # model = "Gemini 3.1 Flash Lite",
        reasoning={'effort':'medium'},
        input=[input_list],
        tools = tools
    )
    
    # getting the output
    llm_output = response.model_dump_json(indent = 2)
    
    llm_output = json.loads(llm_output)
    
    # these are all LOGS which were for debugging 
    # [LOG]print(llm_output)
    # [LOG]print("\n\n\n\n\n\n\n\n")
    # [LOG]print(llm_output['output'][1])
    # [LOG]print("lenght of the output",len(llm_output['output']))
    # [LOG]print(f"this is the llm_output['output]:{llm_output['output']}\n\n")

    # print(json.dumps(llm_output, indent=2))
    
    # function calling
    function_calls=[]
    llm_messages=[]     
    if len(llm_output['output']) != 0:
        for item in llm_output['output']:
            if item['type']=='function_call':
                function_calls.append(item)
                                    
            elif item['type']=='message':
                llm_messages.append(item)
            
        
        # the choice starts here what user will get in response
        response_messages= []
        if function_calls : #this is how we write in python rather than cheking the len
            for function in function_calls:
                function_name = function['name']
                arguments = json.loads(function['arguments'])
            
                if function_name == 'save_task':
                    save_task(arguments)
                    message = {
                            "role": "assistant",
                            "text": f"task : {arguments['title']} saved successufully"
                        }
                    response_messages.append(message['text'])
                
                if function_name == 'list_tasks':
                    # print(f"This is the arguments : {arguments}\n")
                    # print(json.dumps(llm_output['output'][1]['arguments'], indent=2))
                    # arguments = json.loads(llm_output['output'][1]['arguments'])
                    print(f"This is the arguments : {arguments}\n")
                    
                    query = {}
                    for key, value in arguments.items():
                        print(key,value)
                        # Make string searches case-insensitive (e.g., matching 'roman' with 'Roman')
                        if isinstance(value, str):
                            query[key] = {"$regex": f"^{value}$", "$options": "i"}
                        else:
                            query[key] = value

                    print(f"This is the query : {query}\n")

                    document = db_helper.retrieve(query)
                    
                    if not document:
                        message = {
                            "role": "assistant",
                            "text": "No task matched your request."
                        }
                        response_messages.append(message['text'])
                    else:
                        response = ""
                        
                        for task in document:
                            response+=(
                                f"📌 Title: {task.get('title', 'No Title')},\n"
                                f"📝 Description: {task.get('description', 'No Description')}\n"
                                f"----------------------------------\n"
                            )
                        message = {
                            "role": "assistant",
                            "text": response
                        }
                        response_messages.append(message['text'])
                
                
                if function_name == 'update_task':
                    pass
                
                
                if function_name == 'delete_task':
                    pass
                
                
                 
            final_message = "\n".join(response_messages) 
            message = {
                'role':'assistant',
                'text':final_message
            }
            
                    
        elif llm_messages:
            for message in llm_messages:
                for content in message['content']:
                    if content['type']=='output_text':
                        assistant_text=content['text']
                    if content['text']:
                        message = {
                            'role':'assistant',
                            'text':content['text']
                        }
                    else:
                        unexpected_errors = [
                            "I received an unexpected response from the model.",
                            "Something unusual happened while processing your request.",
                            "The response format wasn't recognized."
                        ]
                        message = {
                            'role':'assistant',
                            'text': random.choice(unexpected_errors)
                        }
                    
        else:
            unexpected_errors = [
                "I received an unexpected response from the model.",
                "Something unusual happened while processing your request.",
                "The response format wasn't recognized."
            ]
            message = {
                'role':'assistant',
                'text': random.choice(unexpected_errors)
            }
                            
    else :
        # len(llm_output['output']) == 0 :
        provider_errors = [
            "The AI service is temporarily unavailable. Please try again.",
            "The model is currently busy. Please retry in a moment.",
            "The request timed out. Please try again."
        ]
        message = {
            'role': 'assistant',
            'text': random.choice(provider_errors)
        }
    
    return message