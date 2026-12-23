import time

# Generator function to simulate streaming text word-by-word
def response_generator():
    response = "Xin chào, bạn có thể hỏi tôi về kinh tế, tài chính Việt Nam?"
    for word in response.split():
        yield word + " "
        time.sleep(0.05)