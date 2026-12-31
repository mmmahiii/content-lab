# Posting short videos from Content Lab

Content Lab can queue Instagram Reels on your Windows laptop. Posting starts off. YouTube and TikTok are still manual.

## Try one reel first

1. Leave the laptop awake with Content Lab and Tailscale running. Use a real creator or business page. Test pages cannot post.
2. In **Settings → Your own pages**, connect your Instagram account. Check the name carefully. You can rename an unused page if the token belongs to a different account. Look for **Can post**.
3. Approve one reel. Open it, choose the page and check the caption. Choose **Test without posting**. If it was scheduled, confirm removal first. Follow the Tailscale link if asked, then try again. A new address can take ten minutes to work.
4. Wait for **Instagram accepted the video**. This test sends the video to Instagram but never makes it public. Check phone access still works.
5. When you want a public post, choose **Post now** and confirm. Check the Instagram link, caption, cover and AI label. The app checks the numbers after two days.

### Set a routine

On the page’s **Today** tab, choose **Post the reels I approve**. Only new approvals join the queue. Open older approved reels and choose **Add to queue**. Change the days and times there too. The starting times are Monday, Wednesday, Friday and Sunday at 18:00 in the app’s time zone. If you miss several times, one reel can go out when the app starts. The rest move to free times.

**Post without asking me** needs separate confirmation. It only picks up new reels made for that page that pass every check. Choose **Off** to clear pending posts for the page. A one-off **Post now** still needs your confirmation.

Use **Stop all posting** to pause every page. The spending pause is separate. Pausing one page also stops its posts. A request already sent to Instagram cannot be recalled.

If you see **Check this one**, open Instagram. If the reel is there, use **Mark posted** with its link. If it is not there, choose **It’s not on Instagram** and post it again. The app never retries this by itself. Restoring a backup stops posting and keeps the latest posting records. Review the restored videos before adding them again.

### Connection details

The Connect button logs in to Instagram and comes back to `https://<this laptop>.ts.net:8444/instagram`, a private Tailscale address that only the owner's devices can open. It opens one step at a time and skips whatever is done: the setup on Meta's site (once), adding the account there (once per page), then the login. Each new account must still be an Instagram Tester until Meta reviews the app. Pasting a token still works.

Use Instagram Login with `instagram_business_basic`, `instagram_business_content_publish` and `instagram_business_manage_insights`. Reconnect older accounts to check access. Content Lab uses the same private page token and results collection as before.

While Instagram fetches a video, Funnel shares a random link to one file. It uses a free HTTPS port out of 443, 8443 and 10000. It never needs the app’s ports 3000 or 8000. Keep your existing phone settings. If all three ports are busy, sharing stops.

The posting flow has been tested with fakes only. Verify the permissions, token renewal, video transfer and posting on the laptop before leaving it unattended.

## Platform notes

The platform notes below were checked on 24 December 2026.

Some pages were read as recently saved copies, so recheck the linked page before building on a rule. Anything I could not confirm on an official page is under [Not settled](#not-settled-by-any-official-page-i-could-read).

## The short version

| | YouTube Shorts | Instagram Reels | TikTok |
|---|---|---|---|
| Can Content Lab post publicly to your own pages? | Yes | Yes | No, not as a private tool |
| Platform review first? | None for up to 100 uploads a day | None for accounts you own or manage | Yes, and the rules exclude this kind of tool |
| Set-up | Google Cloud project, then Google sign-in | Professional account, Meta developer app, then sign-in | Post by hand in TikTok |
| Posting limit through the app | 100 uploads a day for the whole project; each channel also has an unpublished limit | 100 posts per account in any 24 hours (see note below) | About 15 a day per account, for approved apps |
| Label our drawn reels as AI? | Not required if clearly unrealistic | Label if the narrator sounds real | Label if the narrator sounds real |
| Biggest risk | Mass-produced, near-identical videos | Realistic AI without a label; copied content | Copied content; running accounts in bulk |

Start with one Instagram page.

## House rules for every platform

These are our recommendations, stricter than the platforms in places.

1. **Make each reel its own idea.** A recurring character or look is fine. The same template with a few words swapped is the main danger on YouTube.
2. **Start slowly.** One page, one to three reels a day. The technical limits are ceilings, not safe targets. No platform publishes a safe number.
3. **Turn on the AI label for narrated reels on Instagram and TikTok.** Both ask for labels on realistic AI audio, and the narrator is an AI voice. TikTok and YouTube say a label alone does not reduce reach.
4. **Never post the same reel on several of your own pages on one platform.** Posting one reel once on each of YouTube, Instagram and TikTok is a different thing, and I found no rule against it.
5. **Use only pictures, clips, music and voices we have the right to use.** This matters most for film and comic pages such as Marvel and DC.
6. **Never open a new account to get around a penalty.**
7. **Review each reel first** unless you have deliberately enabled posting without approval.
8. **No Content Lab logo or watermark** on exported reels. TikTok bans app branding on shared content.

## YouTube

**Approval**
- Since 2 November 2026, apps Google has not verified can upload public videos. Before that, their uploads were locked to private. [Change log][yt-history], [audits][yt-audit]
- An audit is needed only for more than the default daily allowance. [Audits][yt-audit]
- Google sign-in needs its own setting. "Personal" mode works only for the one Google account that created the project. It needs no verification and avoids the weekly sign-in expiry that "Testing" mode has. It cannot be changed later, so do not choose it if anyone else will ever sign in. [App audience][g-audience], [verification exemptions][g-exempt]

**Limits**
- 100 uploads a day per Google project, shared by all channels. [Upload method][yt-insert]
- Each channel also has its own daily limit. It varies by region and channel history, and YouTube gives no number. [Upload errors][yt-errors]
- One app must use exactly one Google project. Do not add projects to gain allowance. [Developer policies][yt-dev]
- One Google account can manage up to 100 channels. [Channels][yt-channels]

**What the app must do**
- Get the person's clear consent before uploading, show the visibility setting and leave them final control of the title and description. Scheduled uploads need specific consent in advance. [Developer policies][yt-dev]
- Always set the visibility. If it is missing, the video usually goes public. [Change log][yt-history]

**AI**
- Disclose realistic altered or generated content, such as a real person saying something they did not say. Also disclose AI-made music that is the main focus of the video. [AI disclosure][yt-ai]
- Clearly unrealistic animation, and AI help with ideas or scripts, need no disclosure. [AI disclosure][yt-ai]
- Repeatedly failing to disclose can lead to removed videos or loss of earnings. Disclosing alone does not limit audience or earnings. [AI disclosure][yt-ai]

**What could hurt a channel**
- **Removal:** the spam policy names "using automated tools or AI to churn out high volumes of similar content with minimal changes". It also covers coordinated networks of channels. YouTube can remove videos, give strikes or close the channel. Three strikes in 90 days can close it. [Spam policy][yt-spam]
- **No earnings:** YouTube will not pay for content that feels interchangeable from video to video. Examples include slideshows, templated storylines and scrolling text with little commentary, and AI videos made from generic templates. A series with its own characters and stories is allowed. **Our text templates are the most exposed.** [Earnings policy][yt-money]
- **Copyright:** three copyright strikes can close the account and linked channels. [Copyright strikes][yt-copyright]
- **It spreads:** after a closure, the owner may not use or create any other YouTube channel. [Terminations][yt-term]

## Instagram

**Approval**
- The page must be a professional account (business or creator). [Publishing][ig-publish]
- Meta says app review is not required when the app is only for a business you own or manage. Add each account to the app in Meta's dashboard. Review is needed to serve other people. [App review][ig-review], [login][ig-login]
- The sign-in lasts 60 days and can be renewed before it expires. [Login][ig-login]

**Limits**
- 100 posts made through apps, per account, in any 24 hours. Meta's page also says 50 in its section on multi-picture posts, so have the app ask Instagram for the current allowance before posting. [Publishing][ig-publish]
- One phone app can switch between five accounts. That is a limit on switching, not on ownership. [Account switching][ig-switch]

**A technical catch**
- With Instagram's own login, Meta collects the video from a public web address. Content Lab shares the file temporarily from the laptop. [Publishing][ig-publish]
- "Trial reels", shown first to people who do not follow you, can be made through the app. They could suit testing. [Publishing][ig-publish]

**AI**
- Meta's labels cover photorealistic images and video, and realistic-sounding audio. Since 2 December 2026, unlabelled realistic AI posts can be left out of recommendations. So can profiles that post them. Adding the label or asking for a review can restore a post. [Meta's announcement][ig-ai]
- News reports say clearly stylised cartoons and animation are exempt. Meta's announcement does not say so. [TechCrunch][ig-ai-news]
- Apps can set the label with `is_ai_generated`. [Change log][ig-changes]

**What could hurt a page**
- **Copied content:** accounts that mostly post other people's work, unchanged or barely changed, lose recommendations to new people. Borders, speed changes, new captions and credit do not count as changes. Recovery takes mostly original posts over a rolling 30 days. [Original content][ig-original]
- **Spam:** Meta bans posting "at very high frequencies". It may restrict accounts at lower frequencies when there are other signs, such as repetitive content. It gives no number. [Spam policy][ig-spam]

## TikTok

**Why Content Lab should not connect to it**
- TikTok lists this as not acceptable: "A utility tool to help upload contents to the account(s) you or your team manages." That describes Content Lab. [Sharing guidelines][tt-share]
- Its app review also says apps "must not be for private or personal use" and asks for a finished public website, privacy policy and terms. [App review][tt-review]
- Until an app passes the audit, its direct posts are visible only to the account owner. [Sharing guidelines][tt-share]
- Sending a draft for the person to finish in TikTok still needs approval, and allows five unfinished drafts in 24 hours. It is not a way round the review. [Drafts][tt-draft], [draft limits][tt-draft-limit]

**What to do instead:** export the reel and caption, then post it in TikTok by hand and choose the AI label there. Reconsider only if Content Lab becomes a public product for other creators.

**AI**
- Label all AI content with realistic images, audio or video. Labelling other fully AI-made content is encouraged. TikTok can add a label itself, which cannot be removed. [AI content][tt-ai]
- The label does not affect distribution. [AI content][tt-ai]
- Even with a label, do not show fake crisis events or fake authorities, anyone under 18, or a private adult without permission. [AI content][tt-ai]

**What could hurt an account**
- The version of the rules I could read is from March 2023. It keeps copied content without creative edits out of the For You feed. It bans accounts run in bulk or through unauthorised automation, and using several accounts to dodge the rules. **Read the current version in a browser before relying on this.** [Integrity rules][tt-integrity]

## Not settled by any official page I could read

- **How many reels a day is safe**, on any platform.
- **YouTube's daily limit for a new channel.**
- **Whether a cartoon with an AI narrator must be labelled.** Instagram and TikTok mention realistic audio, but not this mix. YouTube says nothing direct about a synthetic narrator. Our rule is to label it on Instagram and TikTok.
- **Reposting your own reel on the same page, or across your own pages.** Instagram's originality rules cover copying other people. YouTube's spam policy mentions networks of channels without giving a number.
- **Posting the same reel on all three platforms.** I found no rule for or against it.
- **Whether Google's Personal mode works with every kind of YouTube channel**, especially several under one account. Test this with one private upload.
- **How many accounts one person may own** on Instagram or TikTok.
- **TikTok's current community rules**, and Instagram's own help page on AI labels. Neither could be opened with my tools.

## What Mahi would need to set up

1. **YouTube:** a channel and a free Google Cloud project with YouTube access turned on. No application. Start with one private upload and check it lands on the right channel.
2. **Instagram:** switch the page to a professional account, then create a free Meta developer app and add the page. No review while it only serves Mahi's own pages.
3. **TikTok:** an ordinary account. Nothing to apply for.

[yt-history]: https://developers.google.com/youtube/data/revision_history
[yt-audit]: https://developers.google.com/youtube/data/guides/quota_and_compliance_audits
[yt-insert]: https://developers.google.com/youtube/v3/docs/videos/insert
[yt-errors]: https://support.google.com/youtube/answer/10383400?hl=en
[yt-dev]: https://developers.google.com/youtube/terms/developer-policies
[yt-channels]: https://support.google.com/youtube/answer/3046356?hl=en
[yt-ai]: https://support.google.com/youtube/answer/14328491?hl=en
[yt-spam]: https://support.google.com/youtube/answer/2801973?hl=en
[yt-money]: https://support.google.com/youtube/answer/1311392?hl=en
[yt-copyright]: https://support.google.com/youtube/answer/2814000?hl=en
[yt-term]: https://support.google.com/youtube/answer/2802168?hl=en
[g-audience]: https://support.google.com/cloud/answer/15549945?hl=en
[g-exempt]: https://support.google.com/cloud/answer/13464323?hl=en
[ig-publish]: https://developers.facebook.com/documentation/instagram-platform/content-publishing
[ig-review]: https://developers.facebook.com/documentation/instagram-platform/app-review
[ig-login]: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login
[ig-changes]: https://developers.facebook.com/documentation/instagram-platform/changelog/
[ig-switch]: https://help.instagram.com/1682672155283228
[ig-ai]: https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/
[ig-ai-news]: https://techcrunch.com/2026/12/02/instagram-cracks-down-on-undisclosed-realistic-ai-generated-content/
[ig-original]: https://creators.instagram.com/original-content-guidelines/
[ig-spam]: https://transparency.meta.com/policies/community-standards/spam/
[tt-share]: https://developers.tiktok.com/doc/content-sharing-guidelines/
[tt-review]: https://developers.tiktok.com/docs/en/app-review-guidelines
[tt-draft]: https://developers.tiktok.com/docs/en/content-posting-api-get-started-upload-content
[tt-draft-limit]: https://developers.tiktok.com/doc/content-posting-api-reference-upload-video/
[tt-ai]: https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content
[tt-integrity]: https://www.tiktok.com/community-guidelines/en/integrity-authenticity/
