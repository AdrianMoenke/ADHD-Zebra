// frontend/src/components/Stepper.tsx
import React from "react";

interface Step {
  title: string;
  description?: string;
}

interface StepperProps {
  steps: Step[];
  currentStep: number;
}

export const Stepper: React.FC<StepperProps> = ({ steps, currentStep }) => {
  return (
    <div className="flex flex-wrap items-center gap-4">
      {steps.map((step, index) => {
        const stepNumber = index + 1;
        const isActive = stepNumber === currentStep;
        const isComplete = stepNumber < currentStep;

        return (
          <div key={step.title} className="flex items-center gap-3">
            <div
              className={`flex h-9 w-9 items-center justify-center rounded-full text-sm font-semibold shadow ${
                isActive
                  ? "bg-blue-600 text-white shadow-lg shadow-blue-200"
                  : isComplete
                  ? "bg-blue-50 text-blue-700 border border-blue-200"
                  : "bg-white text-slate-400 border border-slate-200"
              }`}
            >
              {stepNumber}
            </div>
            <div className="min-w-[120px]">
              <div
                className={`text-sm font-semibold ${
                  isActive ? "text-slate-900" : "text-slate-500"
                }`}
              >
                {step.title}
              </div>
              {step.description && (
                <div className="text-xs text-slate-500">{step.description}</div>
              )}
            </div>
            {index < steps.length - 1 && (
              <div className="hidden sm:block h-px w-10 bg-slate-200" />
            )}
          </div>
        );
      })}
    </div>
  );
};
