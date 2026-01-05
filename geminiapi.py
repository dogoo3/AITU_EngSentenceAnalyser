import json

# Gemini API를 사용하여 문장 성분을 분석하고 결과를 JSON으로 반환합니다.
def analyze_sentence_with_gemini(sentence, client, config):
    string = ""
    
    for part in sentence:
        string += f"{list(part.keys())[0]}\n"

    # print(f"넣을 문장 : {string[:-2]}")
    prompt = f"""
    There is a collection of words listed as follows. The division is newline.
    It is divided into {len(sentence)} parts.

    {string}

    Make a natural Korean translation for each collection of these words, and a natural Korean translation of sentences made from listed words.
    And, please return it in the following form.
    The length of the List shall be {len(sentence)+1}.

    input: You\nsee\nwhat you\nwant to see.
    output: [{{'You': '너는'}}, {{'see': '보았다'}}, {{'what you': '너가'}}, {{'want to see.': '보고 싶어 하는'}}, {{'sentence_all': '너는 너가 보고 싶어 하는 것을 보았다.'}}]
    
    input: "I\nca\nn't\nbelieve\nhe\nsaid,\n'The answer\nis\nalways\nC.'\nduring the exam,"\nshe\nwhispered.
    output: [{{'"I': '나는'}}, {{'ca': '할'}}, {{"n't": '수 없었다'}}, {{'believe': '믿을'}}, {{'he': '그가'}}, {{'said,': '말했다는 것을,'}}, {{"'The answer": "'정답은"}}, {{'is': '이다'}}, {{'always': '항상'}}, {{"C,'": "C라는 것을,'"}}, {{"during the exam,'": "시험 중에,'"}}, {{'she': '그녀는'}}, {{'whispered.': '속삭였다.'}}, {{'sentence_all': "나는 그가 시험 중에 '정답은 항상 C야'라고 말했다 는 것을 믿을 수 없었다고 그녀는 속삭였다."}}]
    
    Please answer in the form of the above list only.
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=prompt,
            config=config
        )
        json_text = response.text.strip()
        json_text = json_text.replace('json', '', 1)
        json_text = json.loads(json_text[3:len(json_text)-4])
        return json_text
    except json.JSONDecodeError:
        print(f"❌ Gemini가 반환한 값을 JSON으로 파싱하는 데 실패했습니다: {response.text}")
        return None
    except Exception as e:
        print(f"❌ Gemini API 호출 중 오류 발생: {e}")
        return None

def translate_sentence_with_gemini(sentence, client, config):

    prompt = f"""
    Please provide the Korean translation of the following English sentence.
    Please answer Korean sentence only.
    "{sentence}"
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-lite",
            contents=prompt,
            config=config
        )
        return response.text
    except Exception as e:
        print(f"❌ Gemini API 호출 중 오류 발생: {e}")
        return None
