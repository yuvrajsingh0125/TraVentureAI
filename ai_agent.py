from turtle import st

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
        f"**Contact person name** {task['asignee_name']} \n\n",
        # f"**asignee contact** {task['asignee_contact']} \n\n",
        f"**Description** {task['description']} \n\n"
    )

    return result

#list tasks function
def list_tasks(arguments):
    # print(f"This is the arguments : {arguments}\n")
    # print(json.dumps(llm_output['output'][1]['arguments'], indent=2))
    # arguments = json.loads(llm_output['output'][1]['arguments'])
    # print(f"[LOG]This is the arguments : {arguments}\n")
                    
    query = {}
    for key, value in arguments.items():
        # print("[LOG]",key,value)
        # Make string searches case-insensitive (e.g., matching 'roman' with 'Roman')
        if isinstance(value, str):
            query[key] = {"$regex": f"^{value}$", "$options": "i"}
        else:
            query[key] = value

    print(f"[LOG-list]This is the query : {query}\n")

    document = db_helper.retrieve(query)
    
    if not document:
        return "No task matched your request."
    else:
        response = ""
        
        for task in document:
            response+=(
                f"📌 **Title**: {task.get('title', 'No Title')},\n\n"
                f"📝 **Description**: {task.get('description', 'No Description')}\n\n"
                f"===================================================================\n\n"
            )

    return response

def update_task(arguments):
    print(f"[LOG-update]This is the arguments : {arguments}\n")
    query = {}
    for key, value in arguments.items():
        # print("[LOG]",key,value)
        # Make string searches case-insensitive (e.g., matching 'roman' with 'Roman')
        if isinstance(value, str):
            query[key] = {"$regex": f"^{value}$", "$options": "i"}
        else:
            query[key] = value

    print(f"[LOG-update]This is the query : {query}\n")

    document = db_helper.update({'title':query['title']},arguments)
    
    if not document:
        return "No task matched your request."
    else:
        pass
    response = "✅ Task updated successfully!\n\n"
    response += "Updated fields:\n\n"

    for key, value in arguments.items():
        response += f"• **{key}** : {value}\n\n"

    return response


def delete_task(arguments):
    print(f"[LOG-delete]This is the arguments : {arguments}\n")
    query = {}
    for key, value in arguments.items():
        # print("[LOG]",key,value)
        # Make string searches case-insensitive (e.g., matching 'roman' with 'Roman')
        if isinstance(value, str):
            query[key] = {"$regex": f"^{value}$", "$options": "i"}
        else:
            query[key] = value
        
    result = db_helper.delete({'title':query['title']})

    if not result:
        return "No task matched your request."
    else:
        pass
    response = "✅ Task deleted successfully!\n\n"
    response += "Deleted task:\n\n"
    response += f"📌 **Title**: {arguments.get('title', 'No Title')}\n\n"
    response += f"📝 **Description**: {arguments.get('description', 'No Description')}\n\n"

    return response

# 2. Define a list of callable tools for the model
tools= [
    {
        'type':'function',
        'function': {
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
        }
        },
    {
        'type':"function",
        'function': {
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
        }
        },
    {
        'type':"function",
        'function': {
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
        }
        },
    {
        'type':"function",
        'function': {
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
        }
] 


def agentic_task(input_list):
    # to pass data to the LLM and initialize the calling
    response = openai_client.chat.completions.create(
        # model = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
        model = "gemini-3.1-flash-lite",
        messages=input_list,
        tools = tools
    )
    
    # getting the output
    llm_output = response.model_dump_json(indent = 2)
    # print("[LOG]llm_output",llm_output)
    
    llm_output = json.loads(llm_output)
    # print(json.dumps(llm_output, indent=2))
    
    # print("[LOG]llm_output",llm_output)
    # these are all LOGS which were for debugging 
    
    
    if len(llm_output['choices']) != 0:
        finish_reason = llm_output['choices'][0]['finish_reason']
        message_obj = llm_output['choices'][0]['message']
    
    
        function_calls=[]
        if finish_reason == 'stop':
            print("[LOG]Finish reason: stop")
            if message_obj['content']:
                print("[LOG]Message content:", message_obj['content'])
                message = {
                    'role':'assistant',
                    'text':message_obj['content']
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
        
        elif finish_reason == 'tool_calls':
            print("[LOG]Finish reason: tool_calls")
            if message_obj['tool_calls']:
                print("[LOG]Tool calls:", message_obj['tool_calls'])
                for tool_call in message_obj['tool_calls']:
                    tool_name = tool_call['function']['name']
                    tool_arguments = json.loads(tool_call['function']['arguments'])
                    function_calls.append({'name': tool_name, 'arguments': tool_arguments})
                    print(f"[LOG]Tool name: {tool_name}, Tool arguments: {tool_arguments}")

            if function_calls:
                response_messages= []
                for function in function_calls:
                    function_name = function['name']
                    arguments = function['arguments']
                
                    if function_name == 'save_task':
                        save_task(arguments)
                        message = {
                                "role": "assistant",
                                "text": f"task : {arguments['title']} saved successufully"
                            }
                        response_messages.append(message['text'])
                    
                    if function_name == 'list_tasks':
                        response = list_tasks(arguments)
                        message = {
                            "role": "assistant",
                            "text": response
                        }
                        response_messages.append(message['text'])
                    
                    if function_name == 'update_task':
                        response =update_task(arguments)
                        message = {
                            "role": "assistant",
                            "text": response
                        }
                        response_messages.append(message['text'])
                    
                    if function_name == 'delete_task':
                        delete_task(arguments)
                        message = {
                            "role": "assistant",
                            "text": f"task : {arguments['title']} deleted successufully"
                        }
                        response_messages.append(message['text'])
                
                final_message = "\n".join(response_messages) 
                message = {
                    'role':'assistant',
                    'text':final_message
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