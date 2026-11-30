import json

schema = {
    "type": "function",
    "function": {
        "name": "prime",
        "description": "Return the nth prime number",
        "parameters": {
            "type": "object",
            "properties": {
                "n": {
                    "type": "number",
                    "description": "The nth of the prime number to be computed"
                }
            },
            "required": ["command"]
        }
    }
}

def run(params):

    n = json.loads(params)["n"]
    primes = []
    num = 2

    while len(primes) < n:
        is_prime = True

        for p in primes:
            if p * p > num:
                break
            if num % p == 0:
                is_prime = False
                break

        if is_prime:
            primes.append(num)

        num += 1

    return str(primes[-1])
