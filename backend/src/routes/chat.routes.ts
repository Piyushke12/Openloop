import { Router } from 'express';
import { chatController } from '../controllers/chat.controller';

const router = Router();

// Chat CRUD
router.post('/', chatController.createChat);
router.get('/', chatController.listChats);
router.get('/:chatId', chatController.getChat);
router.patch('/:chatId', chatController.updateChat);
router.delete('/:chatId', chatController.deleteChat);

// Messages
router.get('/:chatId/messages', chatController.getMessages);
router.post('/:chatId/messages', chatController.sendMessage);

// AI Chat endpoint
router.post('/chat', chatController.chat);

export default router;
