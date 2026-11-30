import config
from openai import OpenAI

# msg = [{"role":"bluh",
#         "content":"blooo"},
#         {"role":"Assistant",
#         "content":"Contentanitato"},
#         {"role":"Teacher",
#         "content":"teacher oashtia skakat."}]

def _string_from_msg(messages):
    """This is a helper function that turns a message list consisting of content dictionaries
    to a set of string"""
    txt = ""
    for msg in messages:
        answer = msg["role"] + ":\n" + msg["content"] + "\n" + 30* "-" + "\n"
        txt += answer
    return txt

def _create_summary_from_session_content():
    """ For extracting session contents"""
    return None

def create_chat_session_emb(messages):
    """
    This function creates session embedding:
    The input is the message list that gets converted by the "_string_from_msg"
    function. 
    The output is the embedding and string_messages.
    """
    string_messages = _string_from_msg(messages)

    client = OpenAI(base_url=config.BASE_URL, 
                api_key=config.API_KEY)





    response = client.embeddings.create(input=string_messages,
                         model=config.EMB_MODEL)

    embedding = response.data[0].embedding
    
    # print(response.data[0].embedding)


    return embedding, string_messages

# embedding ,string_messages = create_chat_session_emb(msg)

# print(string_messages)

# print(len(embedding))

