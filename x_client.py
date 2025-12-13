import os
import tweepy
from dotenv import load_dotenv

load_dotenv()


def post_to_x(text: str , keys) -> dict:
    """
    Post text to X and return a dict:
      { "ok": True, "tweet_id": "...", "url": "..." }
    or on failure:
      { "ok": False, "error": "..." }
    """
    api_key = keys["api_key"]
    api_key_secret = keys["api_key_secret"]
    access_token = keys["access_token"]
    access_token_secret = keys["access_token_secret"]

    client = tweepy.Client(
        consumer_key=api_key,
        consumer_secret=api_key_secret,
        access_token=access_token,
        access_token_secret=access_token_secret,
    )
    try:
        response = client.create_tweet(text=text)
        tweet_id = response.data["id"]
        url = f"https://x.com/i/web/status/{tweet_id}"
        return {"ok": True, "tweet_id": tweet_id, "url": url}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# need to add this doc string in the function cause it will be in the workflow !! 
