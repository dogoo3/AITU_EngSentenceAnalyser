import os
import fitz
import ast
import time
from google import genai
from dotenv import load_dotenv
from latex_pdf_creator import init_latexbuilder, input_detail_sentence, input_standard_sentence, make_new_tex

from geminiapi import analyze_sentence_with_gemini, translate_sentence_with_gemini
import editpdf
# from editpdf import extract_sentences_from_page, apply_highlights_to_page
from spacy_analyzer import analysis_sentence_ingredients, merge_with_relative_clauses, translate_to_ingredient_of_korean, merge_punct

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
INPUT_PDF_PATH = os.getenv("INPUT_PDF_PATH")
OUTPUT_PDF_PATH = os.getenv("OUTPUT_PDF_PATH")
START_PAGE = int(os.getenv("START_PAGE"))
END_PAGE = int(os.getenv("END_PAGE"))

def main():
    config = genai.types.GenerateContentConfig(temperature=0.0)
    print(config)
    if not GEMINI_API_KEY or GEMINI_API_KEY == "YOUR_GEMINI_API_KEY":
        print("❌ 오류: .env 파일에 'GEMINI_API_KEY'를 설정해주세요.")
        return

    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception as e:
        print(f"❌ Gemini 클라이언트 초기화 실패: {e}")
        return

    try:
        doc = fitz.open(INPUT_PDF_PATH)
        print(f"🚀 PDF 파일 '{INPUT_PDF_PATH}'을 열었습니다. 총 {len(doc)} 페이지.")
    except FileNotFoundError:
        print(f"❌ 오류: '{INPUT_PDF_PATH}' 파일을 찾을 수 없습니다.")
        return
    except Exception as e:
        print(f"❌ PDF 파일을 여는 중 오류 발생: {e}")
        return

    if not (1 <= START_PAGE <= END_PAGE <= len(doc)):
        print(f"❌ 오류: 페이지 범위가 잘못되었습니다. (1 ~ {len(doc)} 사이로 지정해주세요)")
        doc.close()
        return

    latex_code = init_latexbuilder()

    for page_num in range(START_PAGE, END_PAGE + 1):
        print(f"\n📄 {page_num} 페이지 분석을 시작합니다...")
        current_page = doc[page_num - 1]
        page_highlight_rects = [annot.rect for annot in current_page.annots() if annot.type[1] == 'Highlight']
        sentences = editpdf.extract_sentences_from_page(current_page)
        
        if not sentences:
            print("  - 해당 페이지에서 문장을 찾을 수 없습니다.")
            continue
            
        print(f"  - {len(sentences)}개의 문장을 추출했습니다.")

        # ==========================================================
        # Start core logic
        # ==========================================================
        for sentence in sentences: 
            print(f"문장 성분 분석 시작 : {sentence}")
            ingredient_sentence = analysis_sentence_ingredients(sentence) # 성분 분석 완료
            ingredient_sentence = merge_punct(ingredient_sentence) # None, _SP 병합처리
            ingredient_sentence = merge_with_relative_clauses(ingredient_sentence) # 관계절 병합 로직 수행

            print(f"분석 성분 체계 :\n{ingredient_sentence}")

            isSuccess = True

            translate_sentence = analyze_sentence_with_gemini(ingredient_sentence, client, config) # 각 단어 블록별 번역과 전체 번역 저장
            repeat_count = 1
            while translate_sentence == None: # 값이 없으면 
                time.sleep(3) # 3초 뒤 재요청
                translate_sentence = analyze_sentence_with_gemini(ingredient_sentence, client, config) # 각 단어 블록별 번역과 전체 번역 저장
                if translate_sentence != None: # 값이 들어오면
                    break # 탈출
                else:
                    if(repeat_count >= 3): # 3회 이상 파싱에 실패하면
                        isSuccess = False # 성분명만 기입하도록 한다
                        break
                    print(f"{repeat_count}회 파싱 실패.")
                    repeat_count += 1
                
            translate_to_ingredient_of_korean(ingredient_sentence) # 각 단어 블록의 성분명을 한국어로 변경
            
            if isSuccess == False: # 번역 GEMINI가 연속적으로 실패할 경우 전체 영문장만 작성하고 다른 문장으로 넘어감
                # ingre_idx = 0
                # ingre_key = list(ingredient_sentence[ingre_idx].keys())[0]
                # ingre_value = list(ingredient_sentence[ingre_idx].values())[0]
                # for k, v in zip(ingre_key, ingre_value): 
                #     print("aksdjfklasdjfklasd")
                translate_sentence = translate_sentence_with_gemini(sentence, client, config)
                # print(f"trnas : {translate_sentence}")
                input_standard_sentence(latex_code, translate_sentence)
                input_standard_sentence(latex_code, sentence)
                print("이 문장은 분석을 실패했습니다.")
                continue

            print(f"각단어 블록별 번역과 전체번역 :\n{translate_sentence}")
            print(f"각단어 성분명 번역 :\n{ingredient_sentence}\n\n")

            # LaTeX 문서에 코드 삽입
            if translate_sentence[-1].get("sentence_all"): # 통번역된 문장이 다행히 있으면
                input_standard_sentence(latex_code, translate_sentence[-1]["sentence_all"]) # 전체 번역문장 삽입
            else: # 없으면 통번역을 요청
                translate_sentence = translate_sentence_with_gemini(sentence, client, config)
                input_standard_sentence(latex_code, translate_sentence)


            trans_idx = 0
            ingre_idx = 0

            while trans_idx < len(translate_sentence)-1 and ingre_idx < len(ingredient_sentence): # 단어뭉치별 성분명과 단어뭉치 번역 삽입
                trans_key = list(translate_sentence[trans_idx].keys())[0]
                ingre_key = list(ingredient_sentence[ingre_idx].keys())[0]
                trans_value = list(translate_sentence[trans_idx].values())[0]
                ingre_value = list(ingredient_sentence[ingre_idx].values())[0]

                if trans_key == ingre_key: # 단어 뭉치가 같으면
                    input_detail_sentence(latex_code, trans_key, trans_value, ingre_value)
                else:
                    trans_connect_key = trans_key
                    ingre_connect_key = ingre_key
                    trans_connect_value = trans_value
                    ingre_connect_value = ingre_value
                    while True: # 근접한 성분끼리 조합
                        if len(trans_connect_key) > len(ingre_connect_key): # 번역 블록이 더 큰 경우(Gemini가 단어 뭉치를 붙인 경우)
                            if ingre_idx < len(ingredient_sentence)-1:
                                ingre_idx += 1
                            else: # 인덱스 초과하게 되면 그냥 풀로 기입함
                                input_detail_sentence(latex_code, trans_connect_key, trans_connect_value, ingre_connect_value)
                                break
                            ingre_connect_key += (' '+list(ingredient_sentence[ingre_idx].keys())[0]) # 성분에 키를 붙인다
                            ingre_connect_value += (' ' + list(ingredient_sentence[ingre_idx].values())[0]) # 성분에 값을 붙인다
                            print(f"번역이 더 큼 : {trans_connect_key} : {ingre_connect_key}")
                        else: # 성분 블록이 더 큰 경우(Gemini가 단어 뭉치를 자른 경우)
                            if trans_idx < len(translate_sentence) - 2:
                                trans_idx += 1 # 번역 인덱스를 1 올린다
                            else: # 인덱스 초과하게 되면 그냥 풀로 기입함
                                input_detail_sentence(latex_code, trans_connect_key, trans_connect_value, ingre_connect_value)
                                break
                            trans_connect_key += (' '+list(translate_sentence[trans_idx].keys())[0]) # 번역에 키를 붙인다
                            trans_connect_value += (' '+list(translate_sentence[trans_idx].values())[0]) # 번역에 값을 붙인다
                            print(f"성분이 더 큼 : {trans_connect_key} : {ingre_connect_key}")
                        if trans_connect_key.replace(" ", "").replace("'", "").replace('"', "") == ingre_connect_key.replace(" ", "").replace("'", "").replace('"', ""): # 성분을 더한 문자열이 같으면 새로 더한 문자열을 넣는다
                            input_detail_sentence(latex_code, trans_connect_key, trans_connect_value, ingre_connect_value)
                            break
                
                trans_idx += 1
                ingre_idx += 1
            time.sleep(5)

        make_new_tex(latex_code, base_tex_path="template.tex", out_tex_path="output\output.tex", compile_pdf_flag=True)
            # for translate, ingredient in zip(translate_sentence, ingredient_sentence): 
            #     if list(translate.keys())[0] == list(ingredient+keys())[0]: 
            #         input_detail_sentence(latex_code, list(translate.keys())[0], list(translate.values())[0], list(ingredient.values())[0])
            #     else:
            #         print(f"성분길이 : {len(list(translate.keys())[0])} : {len(list(ingredient.keys())[0])}")
            #         if len(list(translate.keys())[0]) > len(list(ingredient.keys())[0]): 
            #             print("asdf")
            #         else: 
            #             print("zxcv")
        
        # ==========================================================
        # End core logic
        # ==========================================================
    try:
        print(f"\n\n🎉 모든 작업이 완료되었습니다. 결과가 '{OUTPUT_PDF_PATH}' 파일에 저장되었습니다.")
    except Exception as e:
        print(f"\n\n❌ 결과 파일을 저장하는 중 오류 발생: {e}")
    finally:
        doc.close()


if __name__ == "__main__":
    main()
