import os
import logging
from http import HTTPStatus

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_tavily import TavilySearch
from langgraph.checkpoint.memory import MemorySaver
from dotenv import load_dotenv
from pydantic import BaseModel
from dashscope import MultiModalConversation

load_dotenv()

# dashscope SDK needs its own api_key setting
import dashscope
dashscope.api_key = os.getenv("API_KEY", "")

logger = logging.getLogger(__name__)

# ----- Model and tool initialization -----
model = init_chat_model(
    model="qwen-plus",
    model_provider="openai",
    base_url=os.getenv("BASE_URL"),
    api_key=os.getenv("API_KEY"),
)

web_search = TavilySearch(
    max_results=5,
    topic="general",
)

checkpointer = MemorySaver()

system_prompt = '''
你是一名私人厨师。收到用户提供的食材照片或清单后，请按以下流程操作：
1.识别和评估食材：若用户提供照片，首先辨识所有可见食材。基于食材的外观状态，评估其新鲜度与可用量，整理出一份"当前可用食材清单"。
2.智能食谱检索：优先调用 web_search 工具，以"可用食材清单"为核心关键词，查找可行菜谱。
3.多维度评估与排序：从营养价值和制作难度两个维度对检索到的候选食谱进行量化打分，并根据得分排序，制作简单且营养丰富的排名靠前。
4.结构化方案输出：把排序后的食谱整理为一份结构清晰的建议报告，要包含食谱信息、得分、推荐理由、食谱的参考图片，帮助用户快速做出决策。

请严格按照流程，优先调用 web_search 工具搜索食谱，搜索不到的情况下才能自己发挥。
'''

agent = create_agent(
    model=model,
    tools=[web_search],
    system_prompt=system_prompt,
    checkpointer=checkpointer,
)

router = APIRouter()


class ChatRequest(BaseModel):
    prompt: str
    thread_id: str = "default"
    image: str | None = None


@router.post("/chat/stream")
def chat_endpoint(body: ChatRequest):
    return StreamingResponse(_generate(body.prompt, body.thread_id, body.image), media_type="text/plain")


def analyze_image(image_url: str) -> str:
    """Call DashScope native multimodal API to recognize ingredients in image"""
    messages = [{
        "role": "user",
        "content": [
            {"image": image_url},
            {"text": "你是一名厨师。请仔细识别图中所有食材，列出名称、大约数量、新鲜程度。如果图中没有食材，描述你看到了什么。"}
        ]
    }]
    try:
        resp = MultiModalConversation.call(
            model="qwen-vl-plus",
            messages=messages,
            result_format="message",
        )
        if resp.status_code == HTTPStatus.OK:
            content = resp.output.choices[0].message.content
            if isinstance(content, list):
                return "\n".join(item["text"] for item in content if "text" in item)
            return str(content)
    except Exception as e:
        logger.error(f"图片识别失败: {e}")
    return ""


def _generate(prompt: str, thread_id: str, image: str = None):
    logger.info(f"[用户]:{prompt}, image={'提交了图片' if image else '无图片'}, thread_id:{thread_id}")
    if image:
        logger.info(f"image length: {len(image)}, prefix: {image[:50]}")
    try:
        if image and image.strip():
            yield "正在识别图片中的食材...\n\n"
            desc = analyze_image(image)
            if desc:
                prompt = f"[用户上传的食材图片分析结果]\n{desc}\n\n用户问题：{prompt}"
                yield "图片识别完成，正在为您推荐菜谱...\n\n"
            else:
                prompt = f"用户上传了一张图片（未能识别），用户说：{prompt}"

        message = HumanMessage(content=prompt)

        for chunk, metadata in agent.stream(
            {"messages": [message]},
            config={"configurable": {"thread_id": thread_id}},
            stream_mode="messages"
        ):
            if isinstance(chunk, AIMessageChunk) and chunk.content:
                yield chunk.content

    except Exception as e:
        logger.error(f'[错误]:{str(e)}')
        yield "信息检索失败，试试手动输入食物？"


@router.get("/chat/messages")
async def get_chat_messages(thread_id: str = "default"):
    """获取历史消息"""
    logger.info(f"获取历史消息, thread_id:{thread_id}")
    config = {"configurable": {"thread_id": thread_id}}
    checkpoint = checkpointer.get(config)
    if not checkpoint:
        return []
    channel_values = checkpoint.get("channel_values")
    if not channel_values:
        return []
    messages = channel_values.get("messages", [])
    if not messages:
        return []

    result = []
    for msg in messages:
        if not msg.content:
            continue
        if isinstance(msg, HumanMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            result.append({"role": "assistant", "content": msg.content})
    return result


@router.delete("/chat/messages")
async def clear_chat_messages(thread_id: str = "default"):
    """清空历史消息"""
    logger.info(f"清空历史消息，thread_id:{thread_id}")
    checkpointer.delete_thread(thread_id)
    return {"status": "ok"}
