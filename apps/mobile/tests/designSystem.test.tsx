import { fireEvent, render, screen } from "@testing-library/react-native";
import { ArrowRight, Sparkles } from "lucide-react-native";
import { Text } from "react-native";

import { AppButton } from "../src/components/AppButton";
import { RetryState } from "../src/components/AsyncState";
import { Badge } from "../src/components/Badge";
import { BottomNavigator } from "../src/components/BottomNavigator";
import { ChoiceChip, TextField } from "../src/components/FormControls";
import { FrostedSurface } from "../src/components/FrostedSurface";
import { MonoLabel } from "../src/components/MonoLabel";
import { PillOption } from "../src/components/PillOption";
import { StepProgressBar } from "../src/components/StepProgressBar";
import { SurfaceCard } from "../src/components/SurfaceCard";

describe("00-bo-nhan-dien design system primitives", () => {
  it("renders AppButton variants, small size, trailing icon, and disabled state", () => {
    const onPress = jest.fn();
    const variants = ["primary", "lime", "green", "outline", "soft", "ghost", "danger"] as const;

    render(
      <>
        {variants.map((variant) => (
          <AppButton
            icon={Sparkles}
            key={variant}
            label={`btn-${variant}`}
            onPress={onPress}
            size="sm"
            trailingIcon={ArrowRight}
            variant={variant}
          />
        ))}
        <AppButton disabled label="btn-disabled" onPress={onPress} variant="lime" />
      </>
    );

    for (const variant of variants) {
      fireEvent.press(screen.getByRole("button", { name: `btn-${variant}` }));
    }
    expect(onPress).toHaveBeenCalledTimes(variants.length);

    const disabledBtn = screen.getByRole("button", { name: "btn-disabled" });
    expect(disabledBtn.props.accessibilityState.disabled).toBe(true);
    expect(onPress).toHaveBeenCalledTimes(variants.length);
  });

  it("supports TextField focus/blur and hideLabel on default and glass surfaces", () => {
    const onFocus = jest.fn();
    const onBlur = jest.fn();
    render(
      <>
        <TextField label="Tên chuyến đi" onBlur={onBlur} onFocus={onFocus} testID="default-input" />
        <TextField hideLabel label="Email kính mờ" surface="glass" testID="glass-input" />
      </>
    );

    expect(screen.getByText("Tên chuyến đi")).toBeTruthy();
    expect(screen.queryByText("Email kính mờ")).toBeNull();
    expect(screen.getByLabelText("Email kính mờ")).toBeTruthy();

    const defaultInput = screen.getByTestId("default-input");
    fireEvent(defaultInput, "focus");
    fireEvent(defaultInput, "blur");
    expect(onFocus).toHaveBeenCalledTimes(1);
    expect(onBlur).toHaveBeenCalledTimes(1);
  });

  it("renders ChoiceChip, PillOption, Badge, MonoLabel, SurfaceCard, and FrostedSurface", () => {
    const onChip = jest.fn();
    const onOption = jest.fn();

    render(
      <SurfaceCard testID="card">
        <MonoLabel>NGÀY 02 · ĐÀ LẠT</MonoLabel>
        <Badge label="AI đề xuất" tone="lime" />
        <ChoiceChip label="Tất cả" onPress={onChip} selected />
        <PillOption label="Ẩm thực bản địa" onPress={onOption} selected />
        <FrostedSurface intensity="pill" testID="frosted">
          <Text>Langbiang</Text>
        </FrostedSurface>
      </SurfaceCard>
    );

    expect(screen.getByTestId("card")).toBeTruthy();
    expect(screen.getByText("NGÀY 02 · ĐÀ LẠT")).toBeTruthy();
    expect(screen.getByText("AI đề xuất")).toBeTruthy();
    expect(screen.getByTestId("frosted")).toBeTruthy();

    fireEvent.press(screen.getByRole("button", { name: "Tất cả" }));
    fireEvent.press(screen.getByRole("button", { name: "Ẩm thực bản địa" }));
    expect(onChip).toHaveBeenCalledTimes(1);
    expect(onOption).toHaveBeenCalledTimes(1);
  });

  it("renders floating BottomNavigator with 5 tabs, StepProgressBar, and RetryState recovery action", () => {
    const onSelect = jest.fn();
    const onRetry = jest.fn();

    render(
      <>
        <StepProgressBar currentStep={2} totalSteps={5} />
        <RetryState
          actionLabel="Thử lại"
          message="Dịch vụ tạm thời không khả dụng."
          onRetry={onRetry}
          title="Chưa tải được lịch trình"
        />
        <BottomNavigator activeTab="explore" onSelect={onSelect} />
      </>
    );

    expect(screen.getByLabelText("Bước 2/5")).toBeTruthy();
    expect(screen.getByText("Chưa tải được lịch trình")).toBeTruthy();
    fireEvent.press(screen.getByRole("button", { name: "Thử lại" }));
    expect(onRetry).toHaveBeenCalledTimes(1);

    fireEvent.press(screen.getByTestId("bottom-tab-plan"));
    fireEvent.press(screen.getByTestId("bottom-tab-profile"));
    expect(onSelect).toHaveBeenNthCalledWith(1, "plan");
    expect(onSelect).toHaveBeenNthCalledWith(2, "profile");
  });
});
