# Posting short videos from Content Lab

**Draft for planning. Keep automatic posting off.** The dated links below point to the official versions of the developer references I could read on 23 December 2026. They describe what the software can do. They leave some policy questions open.

The separate links under “Still to check” are leads only. Access to those sites was blocked on 23 December 2026. I could not verify their current wording. Treat every open question as a reason to hold that feature back.

## Instagram

- **Posting a video.** Create a media item for the intended Instagram account with the video address, media type and caption. The publish request for that account takes the creation ID. Keep that ID so a second click can be investigated before another upload. [Meta’s create and publish methods, checked 23 Dec 2026][ig-create]
- **Permission and approval.** In the Facebook Login flow, the person approves requested permissions and the app receives a temporary access token. This alone does not tell us which Instagram accounts qualify, which publishing permissions to request or when Meta must review the app. [Meta’s access token guide, checked 23 Dec 2026][ig-auth]
- **Daily limits.** Ask Instagram for the account’s publishing limit. The response has settings and usage fields. These references give no fixed post count or reset time. Leave posting off if the remaining allowance is unclear. [Limit lookup, checked 23 Dec 2026][ig-limit] and [response fields, checked 23 Dec 2026][ig-usage]
- **AI and labels.** The media request has a yes-or-no field called `is_ai_generated`. Ask the creator about AI use before publishing. The field definition does not say which edits require disclosure or what label viewers see. [Media fields, checked 23 Dec 2026][ig-create]
- **Reposting.** The publish method does not establish whether the same video can be posted again, on the same account or across accounts. For now, flag a matching video for review. [Publish method, checked 23 Dec 2026][ig-create]
- **Several accounts.** Meta recommends a separate sign-in session and token per user. Show the destination account before each post. The reference gives no maximum number of profiles one person may run. [Meta’s multiple-user guidance, checked 23 Dec 2026][ig-users]

### Still to check

Check [Instagram publishing](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing/) for account eligibility, app review, Reel settings and the quota window. Check [Meta’s AI labeling guidance](https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/), [Instagram community guidelines](https://help.instagram.com/477434105621119) and [account switching](https://help.instagram.com/1682672155283228) before allowing AI content, repeats or multiple destinations.

## TikTok

- **Sharing and approval.** TikTok’s iPhone developer guide describes an app that lets a person share a video to TikTok. Register the app in the developer portal, add Share Kit and obtain the app credentials after approval. The example sends a video share request and handles TikTok’s response. [Setup, checked 23 Dec 2026][tt-setup] and [video sharing example, checked 23 Dec 2026][tt-share]
- **Direct posting.** The example covers an iPhone handoff. It does not establish that a private web tool can publish straight to accounts it manages, or what review that would take. Keep the final posting decision with the creator. [Share Kit, checked 23 Dec 2026][tt-share]
- **Daily limits.** This guide gives no daily allowance for public posts or pending uploads. Avoid scheduling batches on an assumed limit. [TikTok developer guide, checked 23 Dec 2026][tt-guide]
- **AI and labels.** The example does not specify which AI edits require a label or how a label carries through sharing. Pause the handoff if the creator cannot confirm the disclosure in TikTok. [Sharing example, checked 23 Dec 2026][tt-share]
- **Reposting and several accounts.** TikTok describes individual users signing in and sharing. This guide gives no safe repeat count, permission to distribute copies across profiles, or limit on accounts. Require a separate destination check and hold duplicates. [TikTok developer guide, checked 23 Dec 2026][tt-guide]

### Still to check

Check [Content Posting API access](https://developers.tiktok.com/doc/content-posting-api-get-started/), [sharing guidelines](https://developers.tiktok.com/doc/content-sharing-guidelines/), [Direct Post](https://developers.tiktok.com/doc/content-posting-api-reference-direct-post/) and [upload for creator review](https://developers.tiktok.com/doc/content-posting-api-reference-upload-video/) for permitted uses, audit, consent, visibility and separate caps. Review [AI-generated content](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content), [integrity and authenticity](https://www.tiktok.com/community-guidelines/en/integrity-authenticity/) and [account restrictions](https://support.tiktok.com/en/safety-hc/account-and-user-safety/content-violations-and-bans) before publishing.

## YouTube

- **Uploading and approval.** Ask the channel owner to authorize uploads through Google sign-in. The `youtube.upload` permission is accepted by `videos.insert`. Send the actual video file. Set visibility to private explicitly because the documented default is public. [Upload method and permissions, checked 23 Dec 2026][yt-upload] and [visibility, checked 23 Dec 2026][yt-status]
- **Project review.** Google’s current API reference says uploads from unverified projects are not forced to private. That statement covers visibility only. It leaves the app’s consent-screen verification and audit requirements unresolved. [Visibility rules, checked 23 Dec 2026][yt-status]
- **Daily limits.** Google lists a default allowance of **100 uploads per project per day**, also capped at 100 per minute per project. Each upload request uses one unit of the dedicated upload allowance. Count all channels using the project together. This does not establish a particular channel’s daily allowance. [Upload quota, checked 23 Dec 2026][yt-upload]
- **AI and labels.** Use `status.containsSyntheticMedia` to disclose realistic altered or generated content. Examples include making a real person appear to say something they never said, changing footage of an actual place or event, and inventing a realistic scene. Save the confirmation from the upload because listing videos later does not return this field. The reference leaves the full list of exemptions and viewer label placement open. [Disclosure field, checked 23 Dec 2026][yt-ai]
- **Reposting.** YouTube can reject a duplicate upload to the same channel. The rejection list gives no safe waiting period or permission to repeat the video across channels. Check the earlier upload before trying again. [Rejection reasons, checked 23 Dec 2026][yt-duplicate]
- **Several channels.** Confirm the signed-in channel for each upload. The special option to upload on a content owner’s behalf is reserved for authorized YouTube partners with linked accounts. The reference gives no general channel ownership limit. [Partner restrictions, checked 23 Dec 2026][yt-partner]

### Still to check

Confirm [project approval and uploads](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert), [channel limits](https://support.google.com/youtube/answer/185111?hl=en), [AI disclosure](https://support.google.com/youtube/answer/14328491?hl=en), [spam and repeated posts](https://support.google.com/youtube/answer/2801973?hl=en) and [managing several channels](https://support.google.com/youtube/answer/3046356?hl=en) before expanding beyond a private test.

[ig-create]: https://github.com/facebook/facebook-python-business-sdk/blob/71a8e11d4c46c961f6b41a9391dc885258252eaa/facebook_business/adobjects/iguser.py#L1029-L1105
[ig-auth]: https://github.com/facebook/facebook-python-business-sdk/blob/71a8e11d4c46c961f6b41a9391dc885258252eaa/README.md#L33-L39
[ig-users]: https://github.com/facebook/facebook-python-business-sdk/blob/71a8e11d4c46c961f6b41a9391dc885258252eaa/README.md#L282-L290
[ig-limit]: https://github.com/facebook/facebook-python-business-sdk/blob/71a8e11d4c46c961f6b41a9391dc885258252eaa/facebook_business/adobjects/iguser.py#L617-L635
[ig-usage]: https://github.com/facebook/facebook-python-business-sdk/blob/71a8e11d4c46c961f6b41a9391dc885258252eaa/facebook_business/adobjects/contentpublishinglimitresponse.py#L26-L33
[tt-setup]: https://github.com/tiktok/tiktok-opensdk-ios/blob/cb0cdc785b653c3be116fd1302ec280fbcfac695/README.md#L3-L13
[tt-share]: https://github.com/tiktok/tiktok-opensdk-ios/blob/cb0cdc785b653c3be116fd1302ec280fbcfac695/README.md#L130-L148
[tt-guide]: https://github.com/tiktok/tiktok-opensdk-ios/blob/cb0cdc785b653c3be116fd1302ec280fbcfac695/README.md
[yt-upload]: https://github.com/googleapis/google-api-python-client/blob/66adda091c795bee356fa5289e3093226c92ad7d/googleapiclient/discovery_cache/documents/youtube.v3.json#L3778-L3851
[yt-status]: https://github.com/googleapis/google-api-python-client/blob/66adda091c795bee356fa5289e3093226c92ad7d/googleapiclient/discovery_cache/documents/youtube.v3.json#L12598-L12619
[yt-ai]: https://github.com/googleapis/google-api-python-client/blob/66adda091c795bee356fa5289e3093226c92ad7d/googleapiclient/discovery_cache/documents/youtube.v3.json#L12554-L12558
[yt-duplicate]: https://github.com/googleapis/google-api-python-client/blob/66adda091c795bee356fa5289e3093226c92ad7d/googleapiclient/discovery_cache/documents/youtube.v3.json#L12621-L12639
[yt-partner]: https://github.com/googleapis/google-api-python-client/blob/66adda091c795bee356fa5289e3093226c92ad7d/googleapiclient/discovery_cache/documents/youtube.v3.json#L3814-L3824

## Simplest safe order to connect the three

My recommendation is to clear each platform’s open questions before connecting it. Start with one account, one original video and a person checking the destination, labels and visibility.

1. **YouTube first.** Test a private upload and verify the result in the intended channel. [Visibility, checked 23 Dec 2026][yt-status]
2. **Instagram second.** Confirm publishing permission and remaining quota, then approve one Reel by hand. [Publishing limit, checked 23 Dec 2026][ig-limit]
3. **TikTok last.** Start with a creator-controlled handoff. Leave direct web posting off until the use case and approval route are confirmed. [Sharing example, checked 23 Dec 2026][tt-share]
