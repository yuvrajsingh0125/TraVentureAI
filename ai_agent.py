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
    tripPlan:{{[
        day:[dayNumber,
            dayType,
            activities:[place, time, type ,reason ],
            stops: [place, time, type ]
    ]}}
    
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
    raw_content = content.strip()
    if raw_content.startswith("```"):
        raw_content = raw_content.split("\n", 1)[1] if "\n" in raw_content else raw_content[3:]
    if raw_content.endswith("```"):
        raw_content = raw_content.rsplit("```", 1)[0]
    trip_plan = json.loads(raw_content.strip())
    plan_data = trip_plan.get('tripPlan', trip_plan) if isinstance(trip_plan, dict) else trip_plan
    db['trips'].update_one({'_id': trip_id}, {'$set': {'tripPlan': plan_data}})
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
    
        if finish_reason == 'stop':
            print("[LOG]Finish reason: stop")
            if message_obj.get('content'):
                print("[LOG]Message content:", message_obj['content'])
                message = {
                    'role': 'assistant',
                    'text': message_obj['content']
                }
            else:
                unexpected_errors = [
                    "I received an unexpected response from the model.",
                    "Something unusual happened while processing your request.",
                    "The response format wasn't recognized."
                ]
                message = {
                    'role': 'assistant',
                    'text': random.choice(unexpected_errors)
                }   
        
        elif finish_reason == 'tool_calls':
            print("[LOG]Finish reason: tool_calls")
            tool_calls = message_obj.get('tool_calls', [])
            if tool_calls:
                print("[LOG]Tool calls:", tool_calls)
                # 1. Append assistant message containing tool_calls
                input_list.append({
                    'role': 'assistant',
                    'content': message_obj.get('content'),
                    'tool_calls': tool_calls
                })

                # 2. Execute each tool and append tool result message with tool_call_id
                for tool_call in tool_calls:
                    tool_id = tool_call.get('id')
                    tool_name = tool_call['function']['name']
                    tool_arguments = json.loads(tool_call['function']['arguments'])
                    print(f"[LOG]Tool name: {tool_name}, Tool arguments: {tool_arguments}")

                    if tool_name in registry:
                        tool_result = registry[tool_name]['function'](tool_arguments)
                    else:
                        tool_result = f"Error: Tool '{tool_name}' not found."

                    input_list.append({
                        'role': 'tool',
                        'tool_call_id': tool_id,
                        'content': str(tool_result)
                    })

                # 3. Call the model again with the tool results so it can respond to the user
                return agentic_task(input_list)
            else:
                unexpected_errors = [
                    "I received an unexpected response from the model.",
                    "Something unusual happened while processing your request.",
                    "The response format wasn't recognized."
                ]
                message = {
                    'role': 'assistant',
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