import time

DEFAULT_RESPONSE = "Xin chào, bạn có thể hỏi tôi về kinh tế, tài chính Việt Nam?"


# Generator function to simulate streaming text word-by-word
def response_generator(response: str = DEFAULT_RESPONSE):
    for word in response.split():
        yield word + " "
        time.sleep(0.02)