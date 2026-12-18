from opensearchpy import OpenSearch

client = OpenSearch("http://search:9200")


def on_user_saved(user):
    client.index(index="people", id=user.id, body={"email": user.email, "name": user.email.split("@")[0]})
