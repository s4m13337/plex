import json
import urllib.request
from urllib.parse import urlencode
import config

web_search_url = getattr(config, "WEB_SEARCH_URL", "")

schema = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web to get latest information about a query",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query string"
                }
            },
            "required": ["query"]
        }
    }
}

def run(params):
    query = json.loads(params).get("query")
    query_encoded = urlencode({"s": query})
    if web_search_url == "": return "Web search URL is not configured."
    url = f"{web_search_url}?{query_encoded}"
    r = urllib.request.Request(url=url, method="GET")
    with urllib.request.urlopen(r) as response:
        result = response.read().decode("utf-8")
    return result
