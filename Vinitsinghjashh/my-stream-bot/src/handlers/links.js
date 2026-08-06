const { adminCheck } = require('../middlewares/auth');
const fileService = require('../services/fileService');
const { getFileFromMsg } = require('../utils/helpers');
const logger = require('../utils/logger');
const config = require('../config/config');

/**
 * Advanced Link & Batch Generator.
 */
module.exports = (bot) => {
    const adminStates = new Map();

    // Start Single Link Generation
    bot.action('admin_links', adminCheck, async (ctx) => {
        adminStates.set(ctx.from.id, { type: 'AWAITING_SINGLE' });
        await ctx.editMessageText('📑 *Generate Link*\n\nForward **one file** from your private storage channel (@database72783) now.', {
            parse_mode: 'Markdown'
        });
    });

    // Start Batch Link Generation
    bot.action('admin_batch', adminCheck, async (ctx) => {
        adminStates.set(ctx.from.id, { type: 'AWAITING_BATCH', files: [] });
        await ctx.editMessageText('📦 *Generate Batch*\n\nForward **multiple files** from @database72783.\n\nWhen you are finished, send `/done`.', {
            parse_mode: 'Markdown'
        });
    });

    // Handle Forwarded Messages & Text Links
    bot.on(['document', 'video', 'photo', 'audio', 'voice', 'animation', 'sticker', 'text'], adminCheck, async (ctx) => {
        const state = adminStates.get(ctx.from.id);
        if (!state) return;

        try {
            let fileInfo;

            // Check if it's a Text Link
            if (ctx.message.text && ctx.message.text.startsWith('http')) {
                fileInfo = { fileId: ctx.message.text, type: 'url' };
            } else {
                // Source Validation for Media
                const forwardChat = ctx.message.forward_from_chat;
                const expected = config.storageChannel.replace('@', '').toLowerCase();

                if (!forwardChat || forwardChat.type !== 'channel' || (forwardChat.username && forwardChat.username.toLowerCase() !== expected)) {
                    // Ignore commands like /done or /cancel
                    if (ctx.message.text && ctx.message.text.startsWith('/')) return;
                    return ctx.reply(`❌ *Security Violation*\n\nFiles must originate ONLY from \`${config.storageChannel}\` or be a direct URL.`, { parse_mode: 'Markdown' });
                }
                fileInfo = getFileFromMsg(ctx.message);
            }

            if (!fileInfo) return;

            if (state.type === 'AWAITING_SINGLE') {
                const code = await fileService.generateLink({
                    fileId: fileInfo.fileId,
                    fileType: fileInfo.type,
                    caption: ctx.message.caption || ctx.message.text || '',
                    createdBy: ctx.from.id,
                    isBatch: false
                });

                adminStates.delete(ctx.from.id);
                const link = `https://t.me/${config.botUsername}?start=${code}`;
                await ctx.reply(`✅ *Link Generated*\n\n🔗 Link: ${link}`, { parse_mode: 'Markdown' });

            } else if (state.type === 'AWAITING_BATCH') {
                state.files.push({
                    fileId: fileInfo.fileId,
                    fileType: fileInfo.type,
                    caption: ctx.message.caption || ctx.message.text || ''
                });
                await ctx.reply(`➕ Added to batch (${state.files.length} total).\nSend more or /done to finish.`);
            }

        } catch (error) {
            logger.error('Link processing error:', error);
            await ctx.reply('❌ Error processing input.');
        }
    });

    // Handle Batch Completion
    bot.command('done', adminCheck, async (ctx) => {
        const state = adminStates.get(ctx.from.id);
        if (!state || state.type !== 'AWAITING_BATCH') return;

        if (state.files.length === 0) {
            return ctx.reply('❌ Batch is empty. Please forward some files first.');
        }

        try {
            const code = await fileService.generateLink({
                files: state.files,
                createdBy: ctx.from.id,
                isBatch: true
            });

            adminStates.delete(ctx.from.id);
            const link = `https://t.me/${config.botUsername}?start=${code}`;
            await ctx.reply(`✅ *Batch Link Generated*\n\n📦 Files: ${state.files.length}\n🔗 Link: ${link}`, { parse_mode: 'Markdown' });

        } catch (error) {
            logger.error('Batch generation error:', error);
            await ctx.reply('❌ Failed to generate batch link.');
        }
    });
};
