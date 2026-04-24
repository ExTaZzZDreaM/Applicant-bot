from aiogram import Router
from aiogram.types import Message

router = Router()
@router.message()
async def fixed_reply(message: Message):
    await message.answer("Ведётся приём документов на 2 этап конкурсного отбора")