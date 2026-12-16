from copy import deepcopy


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.received = []

    async def complete(self, messages, tools):
        self.received.append((deepcopy(messages), deepcopy(tools)))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    async def aclose(self):
        pass
