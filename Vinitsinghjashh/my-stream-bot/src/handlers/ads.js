const config = require('../config/config');

module.exports = (bot) => {
    bot.action('view_ads', async (ctx) => {
        const url = config.monetization.miniAppUrl ? `${config.monetization.miniAppUrl}/ad` : null;
        if (!url) return ctx.answerCbQuery('⚠️ Ads not configured!', { show_alert: true });

        await ctx.editMessageText(`📺 *Watch Rewarded Ad*\n\n🎁 Reward: *3 Credits*`, {
            parse_mode: 'Markdown',
            reply_markup: {
                inline_keyboard: [
                    [{ text: '💎 Watch Ad Now', web_app: { url } }],
                    [{ text: '🔙 Back', callback_data: 'earn_options' }]
                ]
            }
        });
    });
};
