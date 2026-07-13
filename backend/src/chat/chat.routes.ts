import { Router } from 'express';
import { chatController } from './chat.controller';

const router = Router();

router.post('/', chatController.createChat);
router.get('/', chatController.listChats);
router.get('/:id', chatController.getChat);
router.delete('/:id', chatController.deleteChat);
router.patch('/:id/title', chatController.updateTitle);
router.post('/stream', chatController.sendMessage);

export default router;
