import spacy
import json

nlp = spacy.load("en_core_web_sm")  

# 명사-동사-형용사-접속사-전치사-부사-한정사-기타 : 빨주노초파남보 하늘 
ingredient_kor = {
    "NN": "일반명사",
    "NNS": "복수명사",
    "NNP": "고유명사",
    "NNPS": "복수고유명사",

    "VB": "동사원형",
    "VBD": "과거형동사",
    "VBG": "현재분사",
    "VBN": "과거분사",
    "VBP": "비3인칭동사",
    "VBZ": "3인칭단수동사",
    "MD": "조동사",
    "RP": "구동사",

    "JJ": "형용사",
    "JJR": "비교급형용사",
    "JJS": "최상급형용사",

    "RB": "부사",
    "RBR": "비교급부사",
    "RBS": "최상급부사",
    "WRB": "의문부사",

    "DT": "한정사",
    "PDT": "전치한정사",
    "PRP": "인칭대명사",
    "PRP$": "소유대명사",
    "WP": "의문대명사",
    "WP$": "소유대명사",
    "WDT": "의문한정사",
    "EX": "존재표지",

    "IN": "전치사",
    "TO": "TO부정사",
    "CC": "등위접속사",

    "CD": "수사",
    "SYM": "기호",
    "LS": "목록표시",
    "UW": "감탄사",
    "FW": "외래어",

    "PP": "전치사구",
    "RB": "부사구",
    "SREL": "관계절"
}

# 문장 성분을 단어별로 분석하여 반환하는 함수
def analysis_sentence_ingredients(sentence):
    doc = nlp(sentence)
    tag = [(token.text, token.tag_) for token in doc]

    # 중복 단어도 순서대로 담기 위해 리스트 사용
    ingre_list = []
    for word, pos_tag in tag:
        if word != pos_tag:
            ingre_list.append({word: pos_tag})
        else:
            ingre_list.append({word: "None"})

    return ingre_list

def merge_pos_tokens(tokens):
    # tokens: list of dicts like [{'word': 'I', 'tag': 'PRP'}, ...]
    # our input: [{'I':'PRP'}, {'took':'VBD'}, ...]
    
    # Convert each dict form {'word': 'TAG'}
    processed = [(list(d.keys())[0], list(d.values())[0]) for d in tokens]

    merged = []
    i = 0
    length = len(processed)

    def is_noun(tag): return tag in ["NN", "NNS", "NNP", "NNPS"]
    def is_adj(tag): return tag in ["JJ", "JJR", "JJS", "VBG", "VBN", "CD"]
    def is_det(tag): return tag in ["DT", "PDT", "PRP$"]
    def is_verb(tag): return tag.startswith("VB")
    
    while i < length:
        word, tag = processed[i]

        # 1) Phrasal Verb: VERB + RP
        if is_verb(tag) and i+1 < length and processed[i+1][1] == "RP":
            merged_word = f"{word} {processed[i+1][0]}"
            merged.append({merged_word: "VB"})
            i += 2
            continue

        # 2) Modal + Verb: MD + VB*
        if tag == "MD" and i+1 < length and is_verb(processed[i+1][1]):
            merged_word = f"{word} {processed[i+1][0]}"
            merged.append({merged_word: "VB"})
            i += 2
            continue

        # 3) Noun Phrase: (DT)? (ADJ)* (NN+)
        if is_det(tag) or is_adj(tag) or is_noun(tag):
            start = i
            # move past determiner
            if is_det(processed[i][1]):
                i += 1
            # move past adjectives
            while i < length and is_adj(processed[i][1]):
                i += 1
            # require at least one noun to confirm noun phrase
            noun_start = i
            while i < length and is_noun(processed[i][1]):
                i += 1

            if noun_start > start:  # valid NP found
                np_words = [w for w, t in processed[start:i]]
                merged_word = " ".join(np_words)
                merged.append({merged_word: "NN"})
                continue
            else:
                # revert if no noun found, process single token
                i = start

        # 4) Otherwise: keep token as is
        merged.append({word: tag})
        i += 1

    return merged

def merge_pos_tokens_preposition(tokens):
    processed = [(list(d.keys())[0], list(d.values())[0]) for d in tokens]

    merged = []
    i = 0
    length = len(processed)

    def is_noun(tag): return tag in ["NN", "NNS", "NNP", "NNPS"]
    def is_adj(tag): return tag in ["JJ", "JJR", "JJS", "VBG", "VBN", "CD"]
    def is_det(tag): return tag in ["DT", "PDT", "PRP$"]
    def is_verb(tag): return tag.startswith("VB")

    # 1차: 명사구 / 구동사 / 조동사 병합
    while i < length:
        word, tag = processed[i]

        # Phrasal Verb: VERB + RP
        if is_verb(tag) and i+1 < length and processed[i+1][1] == "RP":
            merged.append({word + " " + processed[i+1][0]: "VB"})
            i += 2
            continue

        # Modal + Verb: MD + VB*
        if tag == "MD" and i+1 < length and is_verb(processed[i+1][1]):
            merged.append({word + " " + processed[i+1][0]: "VB"})
            i += 2
            continue

        # Noun Phrase: (DT)? (ADJ)* (NN+)
        if is_det(tag) or is_adj(tag) or is_noun(tag):
            start = i
            if is_det(tag):
                i += 1
            while i < length and is_adj(processed[i][1]):
                i += 1
            noun_start = i
            while i < length and is_noun(processed[i][1]):
                i += 1

            if noun_start > start:
                np_words = [w for w, t in processed[start:i]]
                merged.append({" ".join(np_words): "NN"})
                continue
            else:
                i = start

        merged.append({word: tag})
        i += 1

    # 2차: 전치사구 (IN + NP) 병합
    final = []
    j = 0
    while j < len(merged):
        (word, tag) = (list(merged[j].keys())[0], list(merged[j].values())[0])

        # IN + NP → PP
        if tag == "IN" and j+1 < len(merged):
            (next_word, next_tag) = (list(merged[j+1].keys())[0], list(merged[j+1].values())[0])
            if next_tag == "NN":  # 이미 NP로 병합된 경우
                final.append({word + " " + next_word: "PP"})
                j += 2
                continue

        final.append({word: tag})
        j += 1

    return final

# 부사구, 등위구조, 관계절에서 사용하는 병합 함수
def _preprocess(tokens):
    # input: [{'word':TAG}, {'word':TAG}, ...]
    return [(list(d.keys())[0], list(d.values())[0]) for d in tokens]


def _is_noun(t): return t in ["NN", "NNS", "NNP", "NNPS"]
def _is_adj(t):  return t in ["JJ", "JJR", "JJS", "VBG", "VBN", "CD"]
def _is_det(t):  return t in ["DT", "PDT", "PRP$"]
def _is_verb(t): return t.startswith("VB")
def _is_adv(t):  return t in ["RB", "RBR", "RBS", "WRB"]
def _is_wh(t):   return t in ["WDT", "WP", "WP$", "WRB"]

# 부사구 병합
def merge_with_adverb_phrases(tokens):
    processed = _preprocess(tokens)
    merged = []
    i = 0
    L = len(processed)

    # 1차: 기본 구동사 / 조동사 / 명사구
    while i < L:
        w, t = processed[i]

        # Verb + Particle
        if _is_verb(t) and i+1 < L and processed[i+1][1] == "RP":
            merged.append({w + " " + processed[i+1][0]: "VB"})
            i += 2
            continue

        # Modal + Verb
        if t == "MD" and i+1 < L and _is_verb(processed[i+1][1]):
            merged.append({w + " " + processed[i+1][0]: "VB"})
            i += 2
            continue

        # Noun phrase
        if _is_det(t) or _is_adj(t) or _is_noun(t):
            start = i
            if _is_det(t):
                i += 1
            while i < L and _is_adj(processed[i][1]):
                i += 1
            noun_start = i
            while i < L and _is_noun(processed[i][1]):
                i += 1
            if noun_start > start:
                merged.append({" ".join(w for w, t2 in processed[start:i]): "NN"})
                continue
            else:
                i = start

        merged.append({w: t})
        i += 1

    # 2차: 전치사구
    final = []
    j = 0
    while j < len(merged):
        (w, t) = list(merged[j].items())[0]
        if t == "IN" and j+1 < len(merged):
            (nw, nt) = list(merged[j+1].items())[0]
            if nt == "NN":
                final.append({w + " " + nw: "PP"})
                j += 2
                continue
        final.append({w: t})
        j += 1

    # ✅ 3차: 부사구 병합
    result = []
    k = 0
    while k < len(final):
        (w, t) = list(final[k].items())[0]

        # pure RB*
        if _is_adv(t):
            start = k
            while k < len(final) and _is_adv(list(final[k].items())[0][1]):
                k += 1
            words = [list(final[x].keys())[0] for x in range(start, k)]
            result.append({" ".join(words): "RB"})
            continue

        # RB* + JJ
        if _is_adv(t) and k+1 < len(final) and list(final[k+1].values())[0] in ["JJ","JJR","JJS"]:
            merged_words = w + " " + list(final[k+1].keys())[0]
            result.append({merged_words: "JJ"})
            k += 2
            continue

        result.append({w: t})
        k += 1

    return result

# 등위 구조 병합
def merge_with_coordination(tokens):
    base = merge_with_adverb_phrases(tokens)
    merged = []
    i = 0

    while i < len(base):
        (w, t) = list(base[i].items())[0]
        # X CC X
        if i+2 < len(base):
            (w1, t1) = list(base[i+1].items())[0]
            (w2, t2) = list(base[i+2].items())[0]
            if t1 == "CC" and t == t2:  # same category both sides
                merged.append({f"{w} {w1} {w2}": t})  # preserve type
                i += 3
                continue
        merged.append({w: t})
        i += 1
    return merged

# 관계절 / Wh-절 처리 포함
def merge_with_relative_clauses(tokens):
    base = merge_with_coordination(tokens)
    merged = []
    i = 0

    while i < len(base):
        (w, t) = list(base[i].items())[0]

        # WH + (optional MOD/ADV) + VERB (+ optional rest)
        if _is_wh(t) and i+1 < len(base):
            start = i
            i += 1
            while i < len(base) and (list(base[i].values())[0] in ["RB","RBR","RBS","MD"]):
                i += 1
            if i < len(base) and _is_verb(list(base[i].values())[0]):
                i += 1
                # absorb until next NP or CC boundary
                while i < len(base) and list(base[i].values())[0] not in ["NN","NNS","NNP","NNPS","CC"]:
                    i += 1
                words = [list(base[x].keys())[0] for x in range(start, i)]
                merged.append({" ".join(words): "SREL"})
                continue

        merged.append({w: t})
        i += 1

    return merged

def merge_special_open(word, tag, result, open_flag, specialsymbol):
    if open_flag: # open하는 specialsymbol를 만난 다음 단어뭉치의 앞에 specialsymbol를 추가함
        word = specialsymbol + word
        result.append({word: tag})
        return True
    else:
        return False

def merge_special_close(word, tag, result, close_flag, specialsymbol):
    if close_flag and word[0] == specialsymbol: # close하는 specialsymbol를 만나면 단어뭉치의 뒤에 specialsymbol를 추가함
        if result:
            # 마지막 항목의 key와 tag 가져오기
            last_word, last_tag = list(result[-1].items())[0]
            # 마지막 key + 현재 문자
            new_word = last_word + "'"
            # 교체
            result[-1] = {new_word: last_tag}
        return True
    else:
        return False

# None, _SP (콤마 및 콜론, 공백 삭제)
def merge_punct(tokens):
    """
    tokens: [{'word': 'TAG'}, ...] 형태의 list
    - value가 'None'이면 앞 단어에 key(문자) 붙이기
    - value가 '_SP'이면 삭제
    """
    result = []

    print(tokens)

    # 큰따옴표와 작은따옴표 여부 체크
    isSingleQuotes = False
    isDoubleQuotes = False
    isSingleQuotes_open = False
    isDoubleQuotes_open = False

    # 소괄호, 중괄호, 대괄호 처리
    isS_Bracket = False
    isM_Bracket = False
    isL_Bracket = False
    isS_Bracket_open = False
    isM_Bracket_open = False
    isL_Bracket_open = False
    
    for item in tokens:
        # (key, value) 가져오기
        word, tag = list(item.items())[0]
        # 따옴표 계열
        if merge_special_open(word, tag, result, isSingleQuotes_open, "'"):
            isSingleQuotes_open = False
            continue
        if merge_special_close(word, tag, result, isSingleQuotes, "'"):
            isSingleQuotes = False
            continue
        if merge_special_open(word, tag, result, isDoubleQuotes_open, '"'):
            isDoubleQuotes_open = False
            continue
        if merge_special_close(word, tag, result, isDoubleQuotes, '"'):
            isDoubleQuotes = False
            continue

        # 괄호 계열
        if merge_special_open(word, tag, result, isS_Bracket_open, '('):
            isS_Bracket_open = False
            continue
        if merge_special_close(word, tag, result, isS_Bracket, ')'):
            isS_Bracket = False
            continue
        if merge_special_open(word, tag, result, isM_Bracket_open, '{'):
            isM_Bracket_open = False
            continue
        if merge_special_close(word, tag, result, isM_Bracket, '}'):
            isM_Bracket = False
            continue
        if merge_special_open(word, tag, result, isL_Bracket_open, '['):
            isL_Bracket_open = False
            continue
        if merge_special_close(word, tag, result, isL_Bracket, ']'):
            isL_Bracket = False
            continue

        # 1) '_SP' → 스킵
        if tag == '_SP':
            continue

        # 2) 'None' → 앞 dict의 key에 붙이기
        if tag == 'None':
            if result:
                # 마지막 항목의 key와 tag 가져오기
                last_word, last_tag = list(result[-1].items())[0]
                # 마지막 key + 현재 문자
                new_word = last_word + word
                # 교체
                result[-1] = {new_word: last_tag}
            # 'None'은 자체로 추가하지 않음
            continue

        # 3) 닫는 괄호로 시작하면
        # if word[0] == ')':
        #     if result:
        #         # 마지막 항목의 key와 tag 가져오기
        #         last_word, last_tag = list(result[-1].items())[0]
        #         # 마지막 key + 현재 문자
        #         new_word = last_word + word
        #         # 교체
        #         result[-1] = {new_word: last_tag}
        #     continue

        if word[0] == "'": # open하는 작은따옴표를 만났을 때 추가하지 않음
            isSingleQuotes = True
            isSingleQuotes_open = True
            continue

        if word[0] == '"': # open하는 큰따옴표를 만났을 때 추가하지 않음
            isDoubleQuotes = True
            isDoubleQuotes_open = True
            continue
            
        # 괄호 오픈
        if word[0] == '(': # open하는 큰따옴표를 만났을 때 추가하지 않음
            isS_Bracket = True
            isS_Bracket_open = True
            continue
        if word[0] == '{': # open하는 큰따옴표를 만났을 때 추가하지 않음
            isM_Bracket = True
            isM_Bracket_open = True
            continue
        if word[0] == '[': # open하는 큰따옴표를 만났을 때 추가하지 않음
            isL_Bracket = True
            isL_Bracket_open = True
            continue

        # 4) 일반 단어 → 그대로 append
        result.append(item)

    return result


def return_ingredient(ingre):
    if ingre in ingredient_kor:
        return ingredient_kor[ingre]
    else:
        return ""

def translate_to_ingredient_of_korean(parts):
    for part in parts:
        part[list(part.keys())[0]] = return_ingredient(list(part.values())[0])
        # print(f"{list(part.keys())[0]} : {list(part.values())[0]}")
        
# original_sentence = "I took a bite of an apple and it was so delicious that I woke up."
# original_sentence_kor = "사과를 한 입 먹었는데 정신을 차릴 정도로 매우 맛있었다."

# parts = analysis_sentence_ingredients(original_sentence)
# parts = merge_with_relative_clauses(parts)
# print(f"관계절 / Wh절 처리 버전 : \n", merge_with_relative_clauses(parts))

# translate_to_ingredient_of_korean(parts)

# print(parts)

# print(f"원문 : \n", original_sentence)
# print(f"일반 버전(명사, 동사)\n", merge_pos_tokens(parts))
# print(f"전치사 병합 버전 : \n", merge_pos_tokens_preposition(parts))
# print(f"부사구 병합 버전 : \n", merge_with_adverb_phrases(parts))
# print(f"등위구조 병합 버전 : \n", merge_with_coordination(parts))
# print(f"관계절 / Wh절 처리 버전 : \n", merge_with_relative_clauses(parts))

# sentence2 = "I took a bite of the fresh apple."

# parts = analysis_sentence_ingredients(sentence2)

# print(f"원문 : \n", sentence2)
# print(f"일반 버전(명사, 동사)\n", merge_pos_tokens(parts))
# print(f"전치사 병합 버전 : \n", merge_pos_tokens_preposition(parts))
# print(f"부사구 병합 버전 : \n", merge_with_adverb_phrases(parts))
# print(f"등위구조 병합 버전 : \n", merge_with_coordination(parts))
# print(f"관계절 / Wh절 처리 버전 : \n", merge_with_relative_clauses(parts))

# sentence_list = [
#  "I took a bite of an apple and it was so delicious that I woke up."   
# ,"I took a bite of the fresh apple."
# ,"I drank a cup of tea so warm that the morning melted away."
# ,"I heard a song so beautiful that the world felt brand new."
# ,"I opened the window and the breeze carried me into a quiet dream."
# ,"I laughed so hard that even the sky smiled back at me."
# ,"I touched the water and it whispered a secret to my heart."
# ,"I saw the sunlight dance on the wall and everything felt possible."
# ,"I smelled fresh bread and suddenly the day became softer."
# ,"I walked past a garden and the flowers seemed to know my name."
# ,"I sat beneath a tree and the shade wrapped me like a memory."
# ,"I tasted honey so sweet that time gently paused."
# ,"I held a warm mug and felt my worries dissolve."
# ,"I saw a bird glide and I remembered how light life can be."
# ,"I took a deep breath and the world opened quietly."
# ,"I watched the rain fall and it felt like the sky was telling a story."
# ,"I whispered a wish and the wind carried it somewhere kind."
# ,"I closed my eyes and the moment stretched into forever."
# ,"I stepped outside and the air greeted me like an old friend."
# ,"I felt the sunlight on my face and everything made sense for a moment."
# ,"I listened to the leaves rustle and they sounded like laughter."
# ,"I smiled for no reason and suddenly the day smiled back."
# ,"This is the moment that reminded me why I started in the first place."]

# for sentence in sentence_list:
#     parts = analysis_sentence_ingredients(sentence)

#     print(f"원문 : \n", sentence)
#     print(f"일반 버전(명사, 동사)\n", merge_pos_tokens(parts))
#     print(f"전치사 병합 버전 : \n", merge_pos_tokens_preposition(parts))
#     print(f"부사구 병합 버전 : \n", merge_with_adverb_phrases(parts))
#     print(f"등위구조 병합 버전 : \n", merge_with_coordination(parts))
#     print(f"관계절 / Wh절 처리 버전 : \n", merge_with_relative_clauses(parts))