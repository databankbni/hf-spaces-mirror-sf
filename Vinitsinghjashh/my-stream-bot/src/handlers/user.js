const config = require('../config/config');
const deliveryService = require('../services/deliveryService');
const dbService = require('../services/dbService');

module.exports = (bot) => {
    bot.start(async (ctx) => {
        await config.loadDynamicSettings();
        const userId = ctx.from.id;
        const payload = ctx.payload;
        const isAdmin = config.adminIds.includes(userId);

        const user = await dbService.getUser(userId);
        const credits = user?.credits || 0;

        // No Payload: Show Welcome
        if (!payload) {
            let text = `👋 *Welcome to ${config.botName}*\n\n` +
                       `💰 Your Balance: *${credits} Credits*\n` +
                       `📢 Updates: ${config.forceJoin.channelId}\n\n` +
                       `Use buttons below to earn credits!`;

            const btns = [
                [{ text: '💎 Earn Credits', callback_data: 'earn_options' }],
                [{ text: '👤 My Profile', callback_data: 'user_profile' }],
                [{ text: '📢 Join Updates', url: config.forceJoin.channelLink }]
            ];

            if (isAdmin) btns.unshift([{ text: '🛠 Admin Dashboard', callback_data: 'admin_panel_start' }]);
            return ctx.reply(text, { parse_mode: 'Markdown', reply_markup: { inline_keyboard: btns } });
        }

        // Handle File Access Links
        await dbService.updateUser(userId, { lastPayload: payload });

        if (credits > 0 || isAdmin) {
            const delivered = await deliveryService.deliverFile(ctx, payload, userId);
            if (delivered && !isAdmin) await dbService.deductCredit(userId);
        } else {
            return ctx.reply(`🚫 *Insufficient Credits*\n\nYou need 1 credit to get this file.\n\nEarn now:`, {
                parse_mode: 'Markdown',
                reply_markup: {
                    inline_keyboard: [
                        [{ text: '🔗 GPLinks (+5)', callback_data: 'shortlink' }],
                        [{ text: '📺 Watch Ad (+3)', callback_data: 'view_ads' }]
                    ]
                }
            });
        }
    });

    bot.action('earn_options', (ctx) => {
        ctx.editMessageText('💎 *Earn Credits Menu*', {
            parse_mode: 'Markdown',
            reply_markup: {
                inline_keyboard: [
                    [{ text: '🔗 GPLinks (+5)', callback_data: 'shortlink' }],
                    [{ text: '📺 Watch Ad (+3)', callback_data: 'view_ads' }],
                    [{ text: '🔙 Back', callback_data: 'user_back' }]
                ]
            }
        });
    });

    bot.action('user_profile', async (ctx) => {
        const user = await dbService.getUser(ctx.from.id);
        const text = `👤 *Your Profile*\n\n` +
                     `💰 Balance: *${user?.credits || 0} Credits*\n` +
                     `🆔 ID: \`${ctx.from.id}\`\n` +
                     `👑 Status: ${config.adminIds.includes(ctx.from.id) ? 'Admin' : 'User'}`;
        await ctx.editMessageText(text, { parse_mode: 'Markdown', reply_markup: { inline_keyboard: [[{ text: '🔙 Back', callback_data: 'user_back' }]] } });
    });

    bot.action('user_back', async (ctx) => {
        await ctx.deleteMessage();
        await bot.handleUpdate({ message: { text: '/start', from: ctx.from, chat: ctx.chat, date: Date.now()/1000 }, update_id: 0 });
    });
};
