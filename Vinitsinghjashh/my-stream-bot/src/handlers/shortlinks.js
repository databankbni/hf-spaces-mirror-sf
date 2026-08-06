const config = require('../config/config');
const axios = require('axios');

module.exports = (bot) => {
    bot.action('shortlink', async (ctx) => {
        const apiKey = config.monetization.gplinksApiKey;
        const link = `https://t.me/${config.botUsername}?start=sl_${ctx.from.id}`;

        try {
            const res = await axios.get(`https://gplinks.in/api?api=${apiKey}&url=${encodeURIComponent(link)}`);
            if (res.data.shortenedUrl) {
                await ctx.editMessageText(`🔗 *GPLinks Verification*\n\n🎁 Reward: *5 Credits*`, {
                    parse_mode: 'Markdown',
                    reply_markup: {
                        inline_keyboard: [
                            [{ text: '🔗 Open Link', url: res.data.shortenedUrl }],
                            [{ text: '🔙 Back', callback_data: 'earn_options' }]
                        ]
                    }
                });
            }
        } catch (e) { ctx.answerCbQuery('❌ API Error'); }
    });
};
