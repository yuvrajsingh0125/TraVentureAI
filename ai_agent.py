from config import openai_client
import datetime
import json
import random
from databases import db

# db.select_collection('trips')


def outer_trip(arguments):
    arguments['status']='planning'
    arguments['created_at']= datetime.datetime.now()
    arguments['tripPlan'] = []
    # as you told about the return value but i'm not able to fugure it out that which one will work so tell me that and then 
    result = db['trips'].insert_one(arguments)
    trip_id= result.inserted_id
    
    generate_itinerary(trip_id, arguments)
    
    return 'Trip created successfully with ID: {}'.format(trip_id)
    
    
def generate_itinerary(trip_id, arguments):
    # cant think of anything yet let's simplify this code file first remove the unnecessary part and then continue 
    prompt = f"""you are a master trip planner having experiene in the travel industry of decades now you are given a task to plan a trip itinerary from the following things mentioned below
    
    {arguments['destination']}: is the place/destionation this trip will be to
    {arguments['duration']}: will be how long this trip/itinerary would be 
    {arguments.get('budget', 'No budget specified')}:if you are provided with this then this is the limit the expense of this trip should be 
    
    now using these elements the trip will be designed and the output will be while the output should only be in JSON :
    tripPlan:[
        day:[dayNumber,
            dayType,
            activities:[{place, time, type ,reason} ],
            stops: [{place, time, type} ]
    ]
    
    in this 
    day: the will contain data of each day
    dayNumber: the number of the day 
    dayType: the type/style of experience that this day would be around  
    activities: would be a list of all the activites planned on this day which will include the place of activity, time of visit, type of experience , and the reason why this place is recommended
    stops: are the places that are recomended during travel wether to just see or for meals 
    """
    response = openai_client.chat.completions.create(
            # model = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            model = "gemini-3.1-flash-lite",
            messages=[{"role": "user", "content": prompt}]            
        )
    
    llm_output = json.loads(response.model_dump_json(indent=2))
    content = llm_output['choices'][0]['message']['content']
    trip_plan = json.loads(content)
    trip_plan['trip_id']=trip_id
    # now as of it think we're all good but we need to add a function to update the tripPlan in the trips collection with the tripPlan id so that we can easily access it later on
    db['trips'].update_one({'_id': trip_id}, {'$set': {'tripPlan': trip_plan['tripPlan']}})
    return 'Trip itinerary generated and saved successfully for trip ID: {}'.format(trip_id)

# 2. Define a list of callable tools for the model
registry = {
    'outer_trip':{'function':outer_trip,'schema':{
        'type':"function",
        'function': {
            'name':"outer_trip",
            'description':"Save the trip in MongoDB Atlas",
            'parameters':{
                'type':'object',
                'properties':{
                    "title": {
                        "type": "string",
                        "description": "Title of the Trip",
                    },
                    "description": {
                        "type": "string",
                        "description": "Description of the trip",
                    },
                    "duration": {
                        "type": "integer",
                        "description": "number of days and nights or the trip",
                    },
                    "start_date":{
                        'type' : 'string',
                        'description': 'starting date of the trip'
                        },
                    "end_date":{
                        'type' : 'string',
                        'description': 'ending date of the trip'
                        },
                    "destination": {
                        "type": "string",
                        "description": "Name of the place/destination where the trip would lead to ",
                    },
                    "budget": {
                        "type": "string",
                        "description": "budget of the trip in which we need to keep the trip",
                    }
                },
                'required':['destination','duration'],
        }
        }},
    },
}
tools = []
for tool in registry:
    tools.append(registry[tool]['schema'])
    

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
    
    llm_output = json.loads(llm_output)
    # print(json.dumps(llm_output, indent=2))
    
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
                
                    if function_name in registry:
                        function_to_call = registry[function_name]['function'](arguments)
                        # response_messages.append(message['text'])
                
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