import { Platform } from "react-native";

import { IMAGE_USER_AGENT, remoteImageSource } from "../src/components/remoteImageSource";

it("identifies the app to Wikimedia on native so thumbnails are not rejected with 403", () => {
  expect(Platform.OS).not.toBe("web");
  expect(remoteImageSource("https://thumb.wikimedia.org/a.jpg")).toEqual({
    uri: "https://thumb.wikimedia.org/a.jpg",
    headers: { "User-Agent": IMAGE_USER_AGENT }
  });
});
