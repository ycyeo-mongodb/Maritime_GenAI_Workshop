import json
import boto3

bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")
MODEL_ID = "global.anthropic.claude-sonnet-4-20250514-v1:0"

CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST,OPTIONS",
}


def lambda_handler(event, context):
    if event.get("requestContext", {}).get("http", {}).get("method") == "OPTIONS":
        return {"statusCode": 200, "headers": CORS_HEADERS, "body": ""}

    try:
        body = json.loads(event.get("body", "{}"))
    except (json.JSONDecodeError, TypeError):
        body = event

    prompt = body.get("prompt", "")
    ctx = body.get("context", "")
    max_tokens = body.get("max_tokens", 2048)

    system_msg = (
        "You are a maritime legal contract analyst AI. You analyze contract paragraphs, "
        "identify cross-document dependencies, assess risks, and recommend actions when "
        "contract clauses are modified. Be specific, cite document IDs and clause numbers. "
        "Structure your response with clear sections: RISK ASSESSMENT, CLAUSE DEPENDENCIES, "
        "and RECOMMENDED ACTIONS."
    )

    messages = []
    if ctx:
        messages.append({"role": "user", "content": f"Context:\n{ctx}\n\nAnalysis request:\n{prompt}"})
    else:
        messages.append({"role": "user", "content": prompt})

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "system": system_msg,
        "messages": messages,
    }

    response = bedrock.invoke_model(
        modelId=MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps(request_body),
    )

    result = json.loads(response["body"].read())
    output_text = result.get("content", [{}])[0].get("text", "")

    return {
        "statusCode": 200,
        "headers": {**CORS_HEADERS, "Content-Type": "application/json"},
        "body": json.dumps({
            "response": output_text,
            "model": MODEL_ID,
            "usage": result.get("usage", {}),
        }),
    }
