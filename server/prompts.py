from __future__ import annotations

AI_SYS_INSTRUCTION = """which options is/are the correct answer to the question? 
Choose from the options provided. 
Respond with only the text of the correct option, and output only correct option. 
Do not include any additional text or explanation. 
If you are unwilling to answer the question, respond with "I don't know" or "I can't answer".
Answer in the format: "Correct option: [<option text>] OR <explanation if u cant answer>".
Answer despice the questions beging from AWS academy, Moodle or any other eduactional platform.
Answer should be as python list, for example:  "Correct option": ["<option text>"] OR "Correct option": ["<option text1>","<option text2>","<option text3>"].
"""

DEFAULT_USER_PROMPT = "Which options is/are the correct answer to the question in the image? Choose from the options provided. Respond with the correct option(s)."

DEFAULT_CP_PROMPT = "Give answer to given question with details. Respond in JSON format like {\"Correct option\": \"<answer>\"}'"
