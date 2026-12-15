import {
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { resolveBookingPatient } from "./bookingPatient";
import { TextScaleControl } from "./TextScaleControl";
import { calendarQueries } from "./calendarQueries";
import { useDayPolicies } from "./dayPolicies";
import { bookingWindowEnd } from "./BookingDatePicker";
import {
  initialAppointments,
  initialPathologyCases,
  type Appointment,
  type PathologyCase,
} from "./data";
import {
  isDepositSelectionComplete,
  type BookingDraft,
  type ValidationResult,
} from "./scheduler";
import { useAuth } from "./auth";
import {
  AuthLoadingScreen,
  AuthUnavailableScreen,
  ForcedPasswordChangeScreen,
  LoginScreen,
} from "./AuthScreens";
import {
  BrandMark,
} from "./uiPrimitives";
import {
  addCalendarDays,
  addCalendarMonths,
  addCalendarYears,
  periodLabel,
  seoulTodayIso,
  statisticsPeriodLabel,
} from "./calendarDates";
import { hasAnyPermission, NAVIGATION, roleLabel } from "./navigation";
import { Icon } from "./icons";
import { AppointmentDetailDialog } from "./AppointmentDetailDialog";
import { AppointmentChangeDialog } from "./AppointmentChangeDialog";
import {
  AppointmentReasonDialog,
  type AppointmentReasonAction,
} from "./AppointmentReasonDialog";
import {
  BookingWizard,
} from "./BookingWizard";
import {
  PathologyDrawer,
  PathologyLedger,
} from "./PathologyViews";
import { AdminView, StatisticsView } from "./ReportViews";
import {
  VerificationPriorityQueue,
  VerificationQueueView,
} from "./VerificationQueueView";
import {
  DayView,
  MonthView,
  TodayView,
  WeekSchedule,
} from "./ScheduleViews";
import { PatientWorkspace } from "./PatientWorkspace";
import type { AuthUser } from "./api";
import { ApiError } from "./api";
import {
  appointmentsApi,
  mapAppointmentResponse,
} from "./appointmentsApi";
import {
  medicationErrorMessage,
  medicationsApi,
  solePhysician,
  wizardMedicationRequests,
  wizardMedicationTouched,
} from "./medicationsApi";
import type { DrawerState, StatisticsPeriod, ViewId } from "./viewTypes";

function Workbench({
  user,
  csrfToken,
  onLogout,
  logoutError,
}: {
  user: AuthUser;
  csrfToken: string | null;
  onLogout: () => Promise<boolean>;
  logoutError: string;
}) {
  const [activeView, setActiveView] = useState<ViewId>("week");
  const [calendarDate, setCalendarDate] = useState(seoulTodayIso);
  const [statisticsPeriod, setStatisticsPeriod] =
    useState<StatisticsPeriod>("week");
  const [appointments, setAppointments] =
    useState<Appointment[]>(initialAppointments);
  const [backendAppointments, setBackendAppointments] = useState<Appointment[]>([]);
  const appointmentRangeKey = useRef("");
  const [scheduleLoading, setScheduleLoading] = useState(true);
  const [scheduleError, setScheduleError] = useState("");
  const [scheduleRevision, setScheduleRevision] = useState(0);
  const [pathologyCases, setPathologyCases] =
    useState<PathologyCase[]>(initialPathologyCases);
  const [selectedId, setSelectedId] = useState("APT-017");
  const [bookingModal, setBookingModal] = useState<{
    mode: "new" | "edit" | "same-day";
    appointmentId?: string;
  } | null>(null);
  const [drawer, setDrawer] = useState<DrawerState>(null);
  // 확인 업무 화면이 불러온 실제 예약. 달력 기간 밖 예약도 상세를 열 수 있게 한다.
  const [d1Appointments, setD1Appointments] = useState<Appointment[]>([]);
  const [queueAppointments, setQueueAppointments] = useState<Appointment[]>([]);
  // Backend 예약의 변경·취소·No-show·오후 예외 확인 Dialog.
  const [scheduleAction, setScheduleAction] = useState<{
    kind: "change" | AppointmentReasonAction;
    appointmentId: string;
  } | null>(null);
  const [search, setSearch] = useState("");
  const [toast, setToast] = useState("");
  const [loggingOut, setLoggingOut] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const canCreateAppointment =
    hasAnyPermission(user, ["appointment.create"]) &&
    hasAnyPermission(user, ["patient.read"]);
  const canUpdateAppointment = hasAnyPermission(user, ["appointment.update"]);
  const canCreatePatient = hasAnyPermission(user, ["patient.create"]);
  const canCancelAppointment = hasAnyPermission(user, ["appointment.cancel"]);
  const canRecordNoShow = hasAnyPermission(user, ["appointment.no_show"]);
  const canApproveExtension = hasAnyPermission(user, ["schedule_override.approve"]);
  const canVerifyIdentity = hasAnyPermission(user, [
    "verification.secondary",
  ]);
  const canPrimaryVerify = hasAnyPermission(user, ["verification.primary"]);
  const canReadMedication = hasAnyPermission(user, ["medication.read"]);
  const canWriteMedication = hasAnyPermission(user, ["medication.write"]);
  const canDecideMedication = hasAnyPermission(user, ["medication.decision"]);
  const canReadD1 = hasAnyPermission(user, ["d1.read"]);
  const canWriteD1 = hasAnyPermission(user, ["d1.write"]);
  const canMarkPrepared = hasAnyPermission(user, ["procedure.write"]);
  const canWritePathology = hasAnyPermission(user, ["pathology.write"]);
  const visibleNavigation = useMemo(
    () =>
      NAVIGATION.filter((item) =>
        item.id === "booking"
          ? canCreateAppointment
          : hasAnyPermission(user, item.permissions),
      ),
    [canCreateAppointment, user],
  );
  const canOpenConfirmation = visibleNavigation.some(
    (item) => item.id === "confirmation",
  );

  const selectedAppointment =
    backendAppointments.find((appointment) => appointment.id === selectedId) ??
    appointments.find((appointment) => appointment.id === selectedId);
  const editingAppointment =
    bookingModal?.mode === "edit"
      ? [...backendAppointments, ...appointments].find(
          (appointment) => appointment.id === bookingModal.appointmentId,
        )
      : undefined;

  // 달력이 보여 주는 기간과 예약 Wizard가 훑는 예약 창을 모두 덮도록 규칙을 받는다.
  const today = seoulTodayIso();
  const windowEnd = bookingWindowEnd(today);
  const calendarRange = calendarQueries(activeView, calendarDate);
  const calendarRangeStart = calendarRange[0].startDate;
  const calendarRangeEnd = calendarRange[calendarRange.length - 1].endDate;
  const { dayPolicy, error: dayPolicyError } = useDayPolicies(
    calendarRangeStart < today ? calendarRangeStart : today,
    calendarRangeEnd > windowEnd ? calendarRangeEnd : windowEnd,
    scheduleRevision,
  );

  useEffect(() => {
    let cancelled = false;
    setScheduleLoading(true);
    setScheduleError("");
    // 같은 기간을 다시 받을 때는 기존 목록을 둔다. 비우면 열린 상세가 닫혔다 첫 탭으로 다시 열린다.
    const rangeKey = `${activeView}:${calendarDate}`;
    if (appointmentRangeKey.current !== rangeKey) {
      appointmentRangeKey.current = rangeKey;
      setBackendAppointments([]);
    }
    void Promise.all(calendarQueries(activeView, calendarDate).map(
      ({ startDate, endDate }) => appointmentsApi.list(startDate, endDate),
    ))
      .then((pages) => {
        if (!cancelled) setBackendAppointments(pages.flat());
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setBackendAppointments([]);
        setScheduleError(
          error instanceof ApiError
            ? error.message
            : "예약을 조회하지 못했습니다.",
        );
      })
      .finally(() => {
        if (!cancelled) setScheduleLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeView, calendarDate, scheduleRevision]);

  const notify = (message: string, durationMs = 2600) => {
    setToast(message);
    window.setTimeout(() => setToast(""), durationMs);
  };

  const openAppointmentDetail = (appointmentId: string, tab?: string) => {
    setSelectedId(appointmentId);
    setDrawer({ kind: "appointment", id: appointmentId, tab });
  };

  const openDay = (date: string) => {
    setCalendarDate(date);
    setActiveView("day");
    const firstAppointment = appointments
      .filter((appointment) => appointment.date === date)
      .sort((first, second) => first.start.localeCompare(second.start))[0];
    if (firstAppointment) setSelectedId(firstAppointment.id);
  };

  const moveCalendar = (direction: -1 | 1) => {
    if (activeView === "statistics") {
      setCalendarDate((current) =>
        statisticsPeriod === "year"
          ? addCalendarYears(current, direction)
          : statisticsPeriod === "month"
            ? addCalendarMonths(current, direction)
            : addCalendarDays(current, direction * 7),
      );
      return;
    }
    if (activeView === "month") {
      setCalendarDate((current) => addCalendarMonths(current, direction));
      return;
    }
    setCalendarDate((current) =>
      addCalendarDays(current, direction * (activeView === "week" ? 7 : 1)),
    );
  };

  const openNewBooking = () => {
    if (!canCreateAppointment) return;
    setDrawer(null);
    setBookingModal({ mode: "new" });
  };

  const openSameDayUpper = () => {
    if (!canCreateAppointment) return;
    setDrawer(null);
    setBookingModal({ mode: "same-day" });
  };

  const createSameDayExtension = async (
    serviceDate: string,
    startTime: string,
    reason: string,
  ) => {
    if (!csrfToken) {
      throw new Error("보안 세션이 없어 연장 슬롯을 승인할 수 없습니다.");
    }
    return appointmentsApi.createAdditionalSlot(
      serviceDate,
      startTime,
      reason,
      csrfToken,
    );
  };

  const openEditBooking = (appointmentId = selectedId) => {
    if (!canUpdateAppointment || !appointmentId) return;
    const target = backendAppointments.find((item) => item.id === appointmentId);
    if (target) {
      // 실제 예약은 Backend가 바꿀 수 있는 항목만 다루는 전용 Dialog로 변경한다.
      setDrawer(null);
      setScheduleAction({ kind: "change", appointmentId });
      return;
    }
    setDrawer(null);
    setBookingModal({ mode: "edit", appointmentId });
  };

  const verifySelected = () => {
    if (!canVerifyIdentity || !selectedAppointment || selectedAppointment.backendManaged) return;
    setAppointments((current) =>
      current.map((appointment) =>
        appointment.id === selectedAppointment.id
          ? { ...appointment, verification: "완료" as const }
          : appointment,
      ),
    );
    notify(`${selectedAppointment.name}님의 2차 확인을 기록했습니다.`);
  };

  const correctSelectedVerification = (reason: string) => {
    if (!canVerifyIdentity || !selectedAppointment || selectedAppointment.backendManaged) return;
    const correctedAt = new Intl.DateTimeFormat("ko-KR", {
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    }).format(new Date());
    setAppointments((current) => current.map((appointment) =>
      appointment.id === selectedAppointment.id
        ? { ...appointment, verification: "대기" as const, verificationCorrectionReason: reason, verificationCorrectedAt: correctedAt }
        : appointment,
    ));
    notify(`${selectedAppointment.name}님의 2차 확인 완료를 정정했습니다.`);
  };

  const handleLogout = async () => {
    if (loggingOut) return;
    setLoggingOut(true);
    await onLogout();
    setLoggingOut(false);
  };

  const saveBooking = async (
    draft: BookingDraft,
    validation: ValidationResult,
  ): Promise<void> => {
    const patientSex = draft.sex;
    if (!patientSex) {
      notify("환자 성별을 선택해 주세요.");
      return;
    }
    if (!isDepositSelectionComplete(draft)) {
      notify(
        draft.depositStatus === "UNSELECTED"
          ? "예약금 납부 완료 또는 미납으로 예약 중 하나를 선택해 주세요."
          : "예약금 수납 완료 시 금액과 카드·현금 수납 방법을 선택해 주세요.",
      );
      return;
    }
    // 이 검사는 화면 노출 제어용입니다. 실제 권한은 Backend가 다시 검사해야 합니다.
    if (
      (bookingModal?.mode === "edit" && !canUpdateAppointment) ||
      (bookingModal?.mode === "new" && !canCreateAppointment)
    ) {
      notify("이 작업을 수행할 권한이 없습니다.");
      return;
    }
    const medicationDiscontinuations = draft.medicationDiscontinuations
      .filter(
        (medication) =>
          medication.medicationName.trim() &&
          medication.discontinuationDays.trim(),
      )
      .map((medication) => ({
        medicationName: medication.medicationName.trim(),
        discontinuationDays: Number(medication.discontinuationDays),
        doctorConfirmed: medication.doctorConfirmed,
      }));
    const firstMedicationDiscontinuation = medicationDiscontinuations[0];
    if (bookingModal?.mode === "edit" && editingAppointment) {
      const coreChanged =
        editingAppointment.date !== draft.date ||
        editingAppointment.start !== draft.start ||
        editingAppointment.procedure !== draft.procedure ||
        (draft.procedure === "위·대장" &&
          editingAppointment.procedureSet !== draft.procedureSet) ||
        editingAppointment.name !== draft.name ||
        editingAppointment.chartNumber !== draft.chartNumber ||
        editingAppointment.dateOfBirth !== draft.dateOfBirth ||
        editingAppointment.sex !== patientSex ||
        editingAppointment.upperSedation !== draft.upperSedation ||
        editingAppointment.colonSedation !== draft.colonSedation;
      setAppointments((current) =>
        current.map((appointment) =>
          appointment.id === editingAppointment.id
            ? {
                ...appointment,
                name: draft.name,
                chartNumber: draft.chartNumber,
                dateOfBirth: draft.dateOfBirth,
                sex: patientSex,
                careCategory: draft.careCategory,
                procedure: draft.procedure,
                procedureSet:
                  draft.procedure === "위·대장" ? draft.procedureSet : undefined,
                upperSedation: draft.upperSedation,
                colonSedation: draft.colonSedation,
                date: draft.date,
                start: draft.start,
                duration: validation.duration,
                screeningCopay: draft.screeningCopay,
                bowelPreparation:
                  draft.procedure === "위" ? undefined : draft.bowelPreparation,
                medication: draft.medicationsChecked ? "완료" : "대기",
                medicationListMemo: draft.medicationListMemo.trim() || undefined,
                medicationDiscontinuations:
                  medicationDiscontinuations.length > 0
                    ? medicationDiscontinuations
                    : undefined,
                medicationDiscontinuationName:
                  firstMedicationDiscontinuation?.medicationName,
                medicationDiscontinuationDays:
                  firstMedicationDiscontinuation?.discontinuationDays,
                medicationDoctorConfirmed:
                  medicationDiscontinuations.length > 0
                    ? medicationDiscontinuations.every(
                        (medication) => medication.doctorConfirmed,
                      )
                    : undefined,
                additionalExaminations: draft.additionalExaminations,
                deposit: draft.depositStatus === "PAID" ? "완료" : "대기",
                depositUnpaidConfirmed:
                  draft.depositStatus === "UNPAID" || undefined,
                depositAmount: draft.depositAmount,
                depositPaymentMethod: draft.depositStatus === "PAID" && draft.depositPaymentMethod !== "미확인"
                  ? draft.depositPaymentMethod
                  : undefined,
                additionalPrepayment:
                  draft.depositStatus === "PAID" && draft.additionalPrepayment
                    ? true
                    : undefined,
                afternoonException:
                  draft.bucket === "AFTERNOON_EXCEPTION" || undefined,
                exceptionReason: draft.exceptionReason || undefined,
                exceptionConfirmedBy: draft.exceptionConfirmedBy || undefined,
                memo: draft.exceptionMemo || appointment.memo,
                verification: coreChanged ? "대기" : appointment.verification,
                pacs: coreChanged ? "대기" : appointment.pacs,
                d1: coreChanged ? "대기" : appointment.d1,
              }
            : appointment,
        ),
      );
      setSelectedId(editingAppointment.id);
      notify(
        coreChanged
          ? "예약을 변경했습니다. 핵심정보 변경으로 이중확인을 초기화했습니다."
          : "예약 변경을 저장했습니다.",
      );
    } else {
      if (!csrfToken) {
        throw new ApiError(403, "보안 세션 정보가 없습니다. 다시 로그인해 주세요.");
      }
      // 기존 환자를 찾고, 처음 보는 차트번호면 새 환자로 등록한다.
      const patient = await resolveBookingPatient(draft, csrfToken, canCreatePatient);
      // 의사 중단 결정을 함께 저장하려면 결정 의사 Profile이 정확히 한 명 있어야 한다.
      // 예약을 먼저 만들고 복용약만 빠지는 일이 없도록 예약 저장 전에 확인한다.
      const saveMedication = wizardMedicationTouched(draft);
      let physicianId: string | null = null;
      const decidedRows = draft.medicationNone
        ? []
        : draft.medicationDiscontinuations.filter(
            (row) => row.medicationName.trim() && row.discontinuationDays.trim(),
          );
      if (saveMedication && decidedRows.length > 0) {
        const { physician, problem } = solePhysician(await medicationsApi.physicians());
        if (!physician) throw new Error(problem ?? "결정 의사를 확인할 수 없습니다.");
        physicianId = physician.id;
      }
      const response = await appointmentsApi.create(draft, patient.id, csrfToken);
      let medicationError = "";
      if (saveMedication) {
        try {
          const requests = wizardMedicationRequests(draft, physicianId);
          await medicationsApi.saveChecklist(response.id, requests.checklist, null, csrfToken);
          for (const item of requests.items) {
            await medicationsApi.addItem(
              response.id,
              item.medication_name,
              item.decision,
              csrfToken,
            );
          }
        } catch (cause) {
          medicationError = medicationErrorMessage(cause);
        }
      }
      const created = {
        ...mapAppointmentResponse(response),
        deposit: draft.depositStatus === "PAID" ? "완료" as const : "대기" as const,
        depositUnpaidConfirmed: draft.depositStatus === "UNPAID" || undefined,
        depositAmount: draft.depositAmount,
        depositPaymentMethod:
          draft.depositStatus === "PAID" && draft.depositPaymentMethod !== "미확인"
            ? draft.depositPaymentMethod
            : undefined,
        additionalPrepayment:
          draft.depositStatus === "PAID" && draft.additionalPrepayment
            ? true
            : undefined,
      };
      setBackendAppointments((current) => [
        ...current.filter((item) => item.id !== created.id),
        created,
      ]);
      setSelectedId(created.id);
      setCalendarDate(created.date);
      setActiveView("week");
      setScheduleRevision((current) => current + 1);
      if (medicationError) {
        // 예약은 이미 저장됐으므로 다시 저장하면 중복 예약이 된다. 상세에서 이어서 입력한다.
        notify(
          `${created.name}님의 예약은 저장했지만 복용약 기록을 저장하지 못했습니다(${medicationError}). 예약 상세의 준비·약제에서 다시 입력해 주세요.`,
          9000,
        );
      } else {
        const saved = saveMedication ? "예약과 복용약 확인을 저장했습니다." : "예약을 저장했습니다.";
        notify(
          patient.created
            ? `${created.name}님을 신규 환자로 등록하고 ${saved}`
            : `${created.name}님의 ${saved}`,
        );
      }
    }
    setBookingModal(null);
  };

  useEffect(() => {
    if (!logoutError) return;
    setToast(logoutError);
    const timer = window.setTimeout(() => setToast(""), 3200);
    return () => window.clearTimeout(timer);
  }, [logoutError]);

  // 날짜별 규칙을 못 받으면 요일 기본값으로 그리므로, 그 사실을 직원에게 알린다.
  useEffect(() => {
    if (!dayPolicyError) return;
    setToast(dayPolicyError);
    const timer = window.setTimeout(() => setToast(""), 5200);
    return () => window.clearTimeout(timer);
  }, [dayPolicyError]);

  useEffect(() => {
    const activeDefinition = NAVIGATION.find(
      (item) => item.id === activeView,
    );
    if (
      activeDefinition &&
      !hasAnyPermission(user, activeDefinition.permissions)
    ) {
      const firstAllowedView = visibleNavigation.find(
        (item) => item.id !== "booking",
      );
      if (firstAllowedView && firstAllowedView.id !== "booking") {
        setActiveView(firstAllowedView.id);
      }
    }
  }, [activeView, user, visibleNavigation]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      const isTyping =
        target.tagName === "INPUT" ||
        target.tagName === "TEXTAREA" ||
        target.tagName === "SELECT";

      if ((event.ctrlKey && event.key.toLowerCase() === "k") || event.key === "/") {
        event.preventDefault();
        searchRef.current?.focus();
        return;
      }
      if (event.key === "Escape" && drawer && !scheduleAction) {
        event.preventDefault();
        setDrawer(null);
        return;
      }
      if (bookingModal || drawer || scheduleAction || isTyping) return;
      if (
        canCreateAppointment &&
        (event.key === "F2" || event.key.toLowerCase() === "n")
      ) {
        event.preventDefault();
        openNewBooking();
      } else if (
        canUpdateAppointment &&
        (event.key === "F4" || event.key.toLowerCase() === "e")
      ) {
        event.preventDefault();
        openEditBooking();
      } else if (canVerifyIdentity && event.key === "F6") {
        event.preventDefault();
        verifySelected();
      } else if (event.key === "Enter" && selectedId) {
        event.preventDefault();
        setDrawer({ kind: "appointment", id: selectedId });
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const normalizedCalendarSearch = search.trim().toLowerCase();
  const calendarAppointments = backendAppointments.filter((appointment) =>
    appointment.name.toLowerCase().includes(normalizedCalendarSearch) ||
    appointment.chartNumber.toLowerCase().includes(normalizedCalendarSearch),
  );

  const calendarStatus = (
    <div className={`backend-boundary ${scheduleError ? "is-error" : ""}`} role="status">
      <span><strong>Backend 일정</strong>{scheduleLoading
        ? "예약을 불러오는 중입니다."
        : scheduleError || "로그인 권한으로 조회한 저장 예약입니다."}</span>
      {scheduleError && <button type="button" className="secondary-button"
        onClick={() => setScheduleRevision((value) => value + 1)}>다시 조회</button>}
    </div>
  );

  const renderMainView = () => {
    if (activeView === "today") {
      return (
        <TodayView
          appointments={appointments}
          pathologyCases={pathologyCases}
          onSelect={(id) => {
            setSelectedId(id);
            setDrawer({ kind: "appointment", id });
          }}
        />
      );
    }
    if (activeView === "month") {
      return (
        <>
        {calendarStatus}
        {!scheduleLoading && !scheduleError &&
        <MonthView
          appointments={calendarAppointments}
          calendarDate={calendarDate}
          selectedDate={calendarDate}
          onSelectDate={openDay}
        />}
        </>
      );
    }
    if (activeView === "day") {
      return (
        <>
        {calendarStatus}
        {!scheduleLoading && !scheduleError &&
        <DayView
          appointments={calendarAppointments}
          selectedId={selectedId}
          onSelect={(id) => {
            setSelectedId(id);
            setDrawer({ kind: "appointment", id });
          }}
          calendarDate={calendarDate}
        />}
        </>
      );
    }
    if (activeView === "confirmation") {
      return (
        <VerificationQueueView
          revision={scheduleRevision}
          canReadMedication={canReadMedication}
          canReadD1={canReadD1}
          onD1Loaded={setD1Appointments}
          onOpenD1={(appointment) => openAppointmentDetail(appointment.id, "D-1 확인")}
          onLoaded={setQueueAppointments}
          onOpen={(appointment) => openAppointmentDetail(appointment.id)}
          onOpenMedication={(appointment) => openAppointmentDetail(appointment.id, "준비·약제")}
        />
      );
    }
    if (activeView === "pathology") {
      return (
        <PathologyLedger
          cases={pathologyCases}
          onSelect={(id) => setDrawer({ kind: "pathology", id })}
        />
      );
    }
    if (activeView === "patient") {
      return (
        <PatientWorkspace
          user={user}
          csrfToken={csrfToken}
          onNotify={notify}
        />
      );
    }
    if (activeView === "statistics") {
      return (
        <StatisticsView
          appointments={appointments}
          period={statisticsPeriod}
          calendarDate={calendarDate}
          onPeriodChange={setStatisticsPeriod}
        />
      );
    }
    if (activeView === "admin") {
      return (
        <AdminView
          canManageOverrides={canApproveExtension}
          canManageStaff={hasAnyPermission(user, ["identity.manage"])}
          csrfToken={csrfToken}
          onNotify={notify}
          onScheduleChanged={(message) => {
            // 규칙이 바뀌면 달력·예약 Form이 쓰는 날짜별 규칙도 다시 받는다.
            setScheduleRevision((current) => current + 1);
            notify(message);
          }}
        />
      );
    }

    return (
      <WeekSchedule
        appointments={calendarAppointments}
        selectedId={selectedId}
        onSelect={openAppointmentDetail}
        calendarDate={calendarDate}
        onSelectDate={openDay}
        dayPolicy={dayPolicy}
        loading={scheduleLoading}
        loadError={scheduleError}
        onRetry={() => setScheduleRevision((current) => current + 1)}
      />
    );
  };

  // 변경·취소 뒤에는 목록과 날짜별 규칙을 다시 받아 최신 row_version을 쓴다.
  const finishScheduleAction = (message: string) => {
    setScheduleAction(null);
    setDrawer(null);
    setScheduleRevision((current) => current + 1);
    notify(message);
  };
  const staleScheduleAction = (message: string) => {
    setScheduleAction(null);
    setScheduleRevision((current) => current + 1);
    notify(`${message} 최신 내용을 다시 불러왔습니다.`);
  };
  const scheduleActionAppointment = scheduleAction
    ? (backendAppointments.find((item) => item.id === scheduleAction.appointmentId) ??
      queueAppointments.find((item) => item.id === scheduleAction.appointmentId) ??
      d1Appointments.find((item) => item.id === scheduleAction.appointmentId))
    : undefined;

  const drawerAppointment =
    drawer?.kind === "appointment"
      ? backendAppointments.find((appointment) => appointment.id === drawer.id) ??
        queueAppointments.find((appointment) => appointment.id === drawer.id) ??
        d1Appointments.find((appointment) => appointment.id === drawer.id) ??
        appointments.find((appointment) => appointment.id === drawer.id)
      : undefined;
  const drawerPathology =
    drawer?.kind === "pathology"
      ? pathologyCases.find((pathologyCase) => pathologyCase.id === drawer.id)
      : undefined;

  return (
    <div className="app-shell">
      <aside className="navigation-rail" aria-label="주 메뉴">
        <div className="navigation-rail__brand" title="내시경 운영 시스템">
          <BrandMark />
        </div>
        <nav>
          {visibleNavigation.map((item) => (
            <button
              key={item.id}
              className={
                item.id !== "booking" && activeView === item.id ? "is-active" : ""
              }
              onClick={() => {
                if (item.id === "booking") {
                  openNewBooking();
                } else {
                  setActiveView(item.id);
                }
              }}
              title={item.label}
            >
              <Icon name={item.icon} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>
        <button
          className="navigation-rail__logout"
          title="로그아웃"
          onClick={() => void handleLogout()}
          disabled={loggingOut}
        >
          <Icon name="logout" />
          <span>{loggingOut ? "처리 중" : "로그아웃"}</span>
        </button>
      </aside>

      <header className="topbar">
        <div className="topbar__title">
          <h1>내시경 운영 시스템</h1>
          <span>Queue-First Workbench</span>
          <em>합성 데이터</em>
        </div>
        <div className="topbar__actions">
          {canCreateAppointment ? (
            <>
              <button className="same-day-button" onClick={openSameDayUpper}>
                <Icon name="today" />
                당일 위내시경
              </button>
              <button className="primary-button" onClick={openNewBooking}>
                <Icon name="add" />
                새 예약
                <kbd>F2</kbd>
              </button>
            </>
          ) : null}
          <TextScaleControl />
          <button className="icon-button" title="알림">
            <Icon name="bell" />
            <span className="notification-dot">3</span>
          </button>
          <div className="profile-button" aria-label="현재 로그인 사용자">
            <span className="avatar avatar--small">
              {user.display_name.slice(0, 1)}
            </span>
            <span>
              <strong>{user.display_name}</strong>
              <small>{roleLabel(user.roles)}</small>
            </span>
          </div>
          <button
            className="session-button"
            title="현재 세션에서 로그아웃"
            onClick={() => void handleLogout()}
            disabled={loggingOut}
          >
            <Icon name="logout" />
            <span>
              보안 세션
              <strong>{loggingOut ? "종료 중…" : "로그아웃"}</strong>
            </span>
          </button>
        </div>
      </header>

      <main className="app-main">
        <div className="command-bar">
          <div className="date-command">
            <button
              className="icon-button"
              title={
                activeView === "statistics" && statisticsPeriod === "year"
                  ? "이전 연도"
                  : (activeView === "month" ||
                        (activeView === "statistics" && statisticsPeriod === "month"))
                    ? "이전 달"
                    : activeView === "day"
                      ? "이전 날짜"
                      : "이전 주"
              }
              onClick={() => moveCalendar(-1)}
            >
              <Icon name="previous" />
            </button>
            <strong aria-live="polite">
              {activeView === "statistics"
                ? statisticsPeriodLabel(statisticsPeriod, calendarDate)
                : periodLabel(activeView, calendarDate)}
            </strong>
            <button
              className="icon-button"
              title={
                activeView === "statistics" && statisticsPeriod === "year"
                  ? "다음 연도"
                  : (activeView === "month" ||
                        (activeView === "statistics" && statisticsPeriod === "month"))
                    ? "다음 달"
                    : activeView === "day"
                      ? "다음 날짜"
                      : "다음 주"
              }
              onClick={() => moveCalendar(1)}
            >
              <Icon name="next" />
            </button>
            <button
              className="secondary-button"
              onClick={() => {
                setCalendarDate(seoulTodayIso());
                if (!["month", "week", "day", "statistics"].includes(activeView)) {
                  setActiveView("today");
                }
              }}
            >
              <Icon name="today" />
              오늘
            </button>
          </div>
          <label className="global-search">
            <Icon name="search" />
            <input
              ref={searchRef}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="환자명 또는 차트번호 검색"
              aria-label="환자명 또는 차트번호 검색"
            />
            <kbd>Ctrl K</kbd>
          </label>
          <button className="secondary-button print-button" onClick={() => window.print()}>
            <Icon name="print" />
            인쇄
          </button>
        </div>

        {activeView === "week" ? (
          <div className="workbench-grid">
            <VerificationPriorityQueue
              revision={scheduleRevision}
              selectedId={selectedId}
              onLoaded={setQueueAppointments}
              canReadMedication={canReadMedication}
              onOpen={(appointment) => openAppointmentDetail(appointment.id)}
              onOpenMedication={(appointment) =>
                openAppointmentDetail(appointment.id, "준비·약제")
              }
              onRefresh={() => setScheduleRevision((current) => current + 1)}
              onOpenAll={
                canOpenConfirmation ? () => setActiveView("confirmation") : undefined
              }
            />
            {renderMainView()}
          </div>
        ) : (
          <div className="view-wrapper">{renderMainView()}</div>
        )}
      </main>

      {bookingModal && (
        <BookingWizard
          appointment={editingAppointment}
          appointments={bookingModal.mode === "edit" ? appointments : backendAppointments}
          dayPolicy={dayPolicy}
          sameDay={bookingModal.mode === "same-day"}
          canApproveExtension={canApproveExtension}
          onCreateAdditionalSlot={createSameDayExtension}
          onClose={() => setBookingModal(null)}
          onSave={saveBooking}
        />
      )}

      {drawerAppointment && (
        <AppointmentDetailDialog
          // 다른 예약이나 다른 탭으로 열면 탭 상태를 새로 시작한다.
          key={`${drawerAppointment.id}:${drawer?.kind === "appointment" ? (drawer.tab ?? "") : ""}`}
          initialTab={drawer?.kind === "appointment" ? drawer.tab : undefined}
          appointment={drawerAppointment}
          onClose={() => setDrawer(null)}
          onEdit={() => openEditBooking(drawerAppointment.id)}
          onVerify={verifySelected}
          onCorrectVerification={correctSelectedVerification}
          onUpdate={(patch) => {
            if (drawerAppointment.backendManaged) return;
            setAppointments((current) => current.map((item) => item.id === drawerAppointment.id ? { ...item, ...patch } : item));
          }}
          canEdit={canUpdateAppointment && !drawerAppointment.backendManaged}
          canVerify={canVerifyIdentity && !drawerAppointment.backendManaged}
          verification={
            drawerAppointment.backendManaged
              ? {
                  csrfToken,
                  currentUserId: user.id,
                  canPrimary: canPrimaryVerify,
                  canSecondary: canVerifyIdentity,
                  onChanged: (message) => {
                    // 확인 상태가 바뀌면 달력·확인 업무 목록도 새 상태로 다시 받는다.
                    setScheduleRevision((current) => current + 1);
                    if (message) notify(message);
                  },
                }
              : undefined
          }
          medication={
            drawerAppointment.backendManaged
              ? {
                  csrfToken,
                  canRead: canReadMedication,
                  canWrite: canWriteMedication,
                  canDecide: canDecideMedication,
                  onChanged: (message) => {
                    // 복용약 상태가 바뀌면 주간 카드·확인 업무 목록의 약제 표시도 다시 받는다.
                    setScheduleRevision((current) => current + 1);
                    if (message) notify(message);
                  },
                }
              : undefined
          }
          d1={drawerAppointment.backendManaged ? {
            csrfToken, canRead: canReadD1, canWrite: canWriteD1, currentUserId: user.id,
            revision: scheduleRevision,
            onChanged: (message) => { setScheduleRevision((current) => current + 1); if (message) notify(message); },
          } : undefined}
          preparation={
            drawerAppointment.backendManaged
              ? {
                  csrfToken,
                  canWrite: canMarkPrepared,
                  onChanged: (message) => {
                    // 준비 상태가 바뀌면 주간 카드·일간 목록 표시도 다시 받는다.
                    setScheduleRevision((current) => current + 1);
                    if (message) notify(message);
                  },
                }
              : undefined
          }
          backendActions={
            drawerAppointment.backendManaged
              ? {
                  canChange: canUpdateAppointment,
                  canCancel: canCancelAppointment,
                  canRecordNoShow: canRecordNoShow,
                  canConfirmException: canApproveExtension,
                  onAction: (action) =>
                    setScheduleAction({ kind: action, appointmentId: drawerAppointment.id }),
                }
              : undefined
          }
        />
      )}

      {scheduleAction && scheduleActionAppointment && scheduleAction.kind === "change" && (
        <AppointmentChangeDialog
          appointment={scheduleActionAppointment}
          csrfToken={csrfToken}
          onClose={() => setScheduleAction(null)}
          onDone={finishScheduleAction}
          onStale={staleScheduleAction}
        />
      )}

      {scheduleAction && scheduleActionAppointment && scheduleAction.kind !== "change" && (
        <AppointmentReasonDialog
          appointment={scheduleActionAppointment}
          action={scheduleAction.kind}
          csrfToken={csrfToken}
          onClose={() => setScheduleAction(null)}
          onDone={finishScheduleAction}
          onStale={staleScheduleAction}
        />
      )}

      {drawerPathology && (
        <PathologyDrawer
          pathologyCase={drawerPathology}
          onClose={() => setDrawer(null)}
          canWrite={canWritePathology}
          onUpdate={(patch) => {
            setPathologyCases((current) =>
              current.map((pathologyCase) =>
                pathologyCase.id === drawerPathology.id
                  ? { ...pathologyCase, ...patch }
                  : pathologyCase,
              ),
            );
            notify("조직검체 Follow-up 기록을 갱신했습니다.");
          }}
        />
      )}

      {toast && (
        <div className="toast" role="status">
          <Icon name="check" />
          {toast}
        </div>
      )}
    </div>
  );
}

export function App() {
  const auth = useAuth();

  if (auth.phase === "checking") {
    return <AuthLoadingScreen />;
  }

  if (auth.phase === "unavailable") {
    return (
      <AuthUnavailableScreen
        message={auth.sessionNotice}
        onRetry={auth.retrySessionCheck}
      />
    );
  }

  if (!auth.user) {
    return (
      <LoginScreen
        onLogin={auth.login}
        isSubmitting={auth.phase === "authenticating"}
        error={auth.loginError}
        notice={auth.sessionNotice}
      />
    );
  }

  if (auth.user.must_change_password) {
    return (
      <ForcedPasswordChangeScreen
        user={auth.user}
        onChangePassword={auth.changePassword}
        onLogout={auth.logout}
        isSubmitting={auth.passwordChangePending}
        error={auth.passwordChangeError}
      />
    );
  }

  return (
    <Workbench
      user={auth.user}
      csrfToken={auth.csrfToken}
      onLogout={auth.logout}
      logoutError={auth.logoutError}
    />
  );
}
